"""Report generation API endpoints with real generation."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.storage import StorageService, get_storage
from app.models.report import InspectionReport, ReportFormat, ReportStatus
from app.models.user import User
from app.services.report_service import generate_report as gen_report

router = APIRouter()


@router.post("/generate")
async def create_report(
    title: str = Query(...),
    report_type: str = Query("single_defect"),
    format: str = Query("pdf"),
    inspection_ids: str = Query(""),  # comma-separated
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Generate an inspection report from real detection data."""
    ids = [int(x) for x in inspection_ids.split(",") if x.strip()] if inspection_ids else []

    if not ids:
        # Auto-fetch the user's most recent inspection
        from app.models.inspection import InspectionSession
        from app.core.database import async_session_factory
        async with async_session_factory() as db:
            result = await db.execute(
                select(InspectionSession)
                .where(InspectionSession.user_id == current_user.id)
                .order_by(InspectionSession.created_at.desc())
                .limit(1)
            )
            insp = result.scalar_one_or_none()
            if insp:
                ids = [insp.id]

    if not ids:
        raise HTTPException(400, "没有可用的检测数据，请先进行缺陷检测")

    try:
        result = await gen_report(
            user_id=current_user.id,
            title=title,
            report_type=report_type,
            inspection_ids=ids,
            format=format,
        )
        return result
    except Exception as e:
        raise HTTPException(500, f"报告生成失败: {e}")


@router.get("/list")
async def list_reports(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    """List user's generated reports from database."""
    offset = (page - 1) * page_size

    result = await db.execute(
        select(InspectionReport)
        .where(InspectionReport.user_id == current_user.id)
        .order_by(InspectionReport.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    reports = result.scalars().all()

    total_result = await db.execute(
        select(func.count(InspectionReport.id)).where(
            InspectionReport.user_id == current_user.id
        )
    )
    total = total_result.scalar() or 0

    return {
        "items": [
            {
                "uuid": r.uuid,
                "title": r.title,
                "report_type": r.report_type,
                "format": r.format.value,
                "status": r.status.value,
                "file_size": r.file_size,
                "inspection_count": len(r.inspection_ids or []),
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in reports
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/{report_uuid}")
async def get_report(
    report_uuid: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Get a single report's details."""
    result = await db.execute(
        select(InspectionReport).where(
            InspectionReport.uuid == report_uuid,
            InspectionReport.user_id == current_user.id,
        )
    )
    r = result.scalar_one_or_none()
    if not r:
        raise HTTPException(404, "报告不存在")

    return {
        "uuid": r.uuid,
        "title": r.title,
        "report_type": r.report_type,
        "format": r.format.value,
        "status": r.status.value,
        "file_size": r.file_size,
        "inspection_ids": r.inspection_ids,
        "report_data": r.report_data,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


@router.get("/{report_uuid}/download")
async def download_report(
    report_uuid: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    storage: StorageService = Depends(get_storage),
):
    """Download a generated report file."""
    result = await db.execute(
        select(InspectionReport).where(
            InspectionReport.uuid == report_uuid,
            InspectionReport.user_id == current_user.id,
        )
    )
    r = result.scalar_one_or_none()
    if not r:
        raise HTTPException(404, "报告不存在")
    if r.status != ReportStatus.COMPLETED or not r.storage_key:
        raise HTTPException(400, "报告尚未生成完成")

    url = storage.generate_presigned_url(r.storage_key)
    return RedirectResponse(url=url)
