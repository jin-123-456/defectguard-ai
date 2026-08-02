"""Dashboard API endpoints for analytics and metrics."""


from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_role
from app.core.database import get_db
from app.models.defect import DefectRecord
from app.models.inspection import InspectionSession
from app.models.report import InspectionReport
from app.models.user import User

router = APIRouter()


@router.get("/overview")
async def get_overview(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Get dashboard overview metrics."""
    now = datetime.now(timezone.utc)
    last_7d = now - timedelta(days=7)
    last_30d = now - timedelta(days=30)

    # Total inspections
    total_result = await db.execute(select(func.count(InspectionSession.id)))
    total_inspections = total_result.scalar() or 0

    # Inspections last 7 days
    recent_result = await db.execute(
        select(func.count(InspectionSession.id)).where(
            InspectionSession.created_at >= last_7d
        )
    )
    recent_inspections = recent_result.scalar() or 0

    # Total defects detected
    defects_result = await db.execute(select(func.count(DefectRecord.id)))
    total_defects = defects_result.scalar() or 0

    # Defects by severity
    severity_result = await db.execute(
        select(
            DefectRecord.severity,
            func.count(DefectRecord.id),
        ).group_by(DefectRecord.severity)
    )
    by_severity = {row[0]: row[1] for row in severity_result.all()}

    # Reports generated
    reports_result = await db.execute(select(func.count(InspectionReport.id)))
    total_reports = reports_result.scalar() or 0

    return {
        "total_inspections": total_inspections,
        "recent_inspections_7d": recent_inspections,
        "total_defects": total_defects,
        "defects_by_severity": by_severity,
        "total_reports": total_reports,
    }


@router.get("/defect-trends")
async def get_defect_trends(
    days: int = 30,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    """Get daily defect count trends."""
    start_date = datetime.now(timezone.utc) - timedelta(days=days)

    result = await db.execute(
        select(
            func.date(DefectRecord.created_at).label("date"),
            DefectRecord.defect_type,
            func.count(DefectRecord.id).label("count"),
        )
        .where(DefectRecord.created_at >= start_date)
        .group_by(func.date(DefectRecord.created_at), DefectRecord.defect_type)
        .order_by(func.date(DefectRecord.created_at))
    )

    trends = {}
    for row in result.all():
        date_str = str(row.date)
        if date_str not in trends:
            trends[date_str] = {}
        trends[date_str][row.defect_type] = row.count

    return [{"date": k, **v} for k, v in sorted(trends.items())]


@router.get("/top-defects")
async def get_top_defects(
    limit: int = 10,
    days: int = 30,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    """Get top defect types by frequency."""
    start_date = datetime.now(timezone.utc) - timedelta(days=days)

    result = await db.execute(
        select(
            DefectRecord.defect_type,
            func.count(DefectRecord.id).label("count"),
            func.avg(DefectRecord.confidence).label("avg_confidence"),
        )
        .where(DefectRecord.created_at >= start_date)
        .group_by(DefectRecord.defect_type)
        .order_by(func.count(DefectRecord.id).desc())
        .limit(limit)
    )

    return [
        {"defect_type": row.defect_type, "count": row.count, "avg_confidence": round(float(row.avg_confidence), 3)}
        for row in result.all()
    ]


@router.get("/system-health")
async def get_system_health(
    current_user: User = Depends(require_role("admin")),
) -> dict[str, Any]:
    """Get system health metrics (admin only)."""
    import psutil

    return {
        "cpu_percent": psutil.cpu_percent(interval=1),
        "memory_percent": psutil.virtual_memory().percent,
        "disk_percent": psutil.disk_usage("/").percent,
    }
