"""Inspection API endpoints for image upload and defect detection."""


from typing import Optional, Any

from fastapi import APIRouter, Depends, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.storage import StorageService, get_storage
from app.models.defect import DefectRecord, DefectSeverity
from app.models.inspection import InspectionSession, InspectionStatus
from app.models.user import User
from app.schemas.inspection import (
    BatchInspectionRequest,
    InspectionRequest,
    InspectionResponse,
    TaskStatusResponse,
)
from app.tasks.inference_tasks import run_batch_inspection, run_single_inspection

router = APIRouter()


@router.post("/upload")
async def upload_image(
    file: UploadFile,
    current_user: User = Depends(get_current_user),
    storage: StorageService = Depends(get_storage),
) -> dict[str, str]:
    """Upload an image file for inspection. Returns the storage key for later use."""
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="File must be an image")

    contents = await file.read()
    if len(contents) > 50 * 1024 * 1024:  # 50MB limit
        raise HTTPException(status_code=400, detail="File too large (max 50MB)")

    import uuid
    from datetime import datetime, timezone

    ext = file.filename.rsplit(".", 1)[-1] if file.filename and "." in file.filename else "jpg"
    object_key = f"uploads/{current_user.id}/{datetime.now(timezone.utc).strftime('%Y/%m/%d')}/{uuid.uuid4()}.{ext}"

    url = storage.upload_file(contents, object_key, content_type=file.content_type or "image/jpeg")

    return {"object_key": object_key, "url": url, "filename": file.filename}


@router.post("/detect", response_model=InspectionResponse)
async def detect_defects(
    request: InspectionRequest,
    image_key: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    storage: StorageService = Depends(get_storage),
) -> InspectionResponse:
    """Run defect detection on an uploaded image (synchronous for single images)."""
    from app.services.cv_service import CVService

    cv = CVService(model_version=request.model_version)

    # Download image from storage
    image_data = storage.download_file(image_key)

    # Run inference
    result = cv.detect(image_data, confidence_threshold=request.confidence_threshold)

    # Generate annotated image with bounding boxes
    import uuid as _uuid
    annotated_key = f"inspections/{current_user.id}/annotated/{_uuid.uuid4()}.jpg"
    try:
        annotated_img = cv.annotate_image(image_data, result["defects"])
        storage.upload_file(annotated_img, annotated_key, "image/jpeg")
    except Exception:
        annotated_key = None

    # Save inspection session
    session = InspectionSession(
        user_id=current_user.id,
        original_image_key=image_key,
        annotated_image_key=annotated_key,
        image_width=result.get("image_width"),
        image_height=result.get("image_height"),
        status=InspectionStatus.COMPLETED,
        model_version=result.get("model_version"),
        processing_time_ms=result.get("processing_time_ms"),
        total_defects=len(result["defects"]),
        critical_count=sum(1 for d in result["defects"] if d["severity"] == "critical"),
        major_count=sum(1 for d in result["defects"] if d["severity"] == "major"),
        minor_count=sum(1 for d in result["defects"] if d["severity"] == "minor"),
    )
    db.add(session)
    await db.flush()

    # Save defect records
    for det in result["defects"]:
        defect = DefectRecord(
            inspection_id=session.id,
            defect_type=det["defect_type"],
            severity=DefectSeverity(det["severity"]),
            confidence=det["confidence"],
            description=det.get("description"),
            bbox_x=det["bbox"]["x"],
            bbox_y=det["bbox"]["y"],
            bbox_w=det["bbox"]["w"],
            bbox_h=det["bbox"]["h"],
        )
        db.add(defect)

    await db.flush()
    await db.refresh(session)

    return InspectionResponse(
        id=session.id,
        uuid=session.uuid,
        status=session.status.value,
        original_image_url=storage.get_public_url(session.original_image_key),
        annotated_image_url=storage.get_public_url(session.annotated_image_key) if session.annotated_image_key else None,
        image_width=session.image_width,
        image_height=session.image_height,
        total_defects=session.total_defects,
        critical_count=session.critical_count,
        major_count=session.major_count,
        minor_count=session.minor_count,
        defects=result["defects"],
        processing_time_ms=session.processing_time_ms,
        model_version=session.model_version,
        created_at=session.created_at,
    )


@router.post("/batch", response_model=TaskStatusResponse)
async def batch_inspect(
    request: BatchInspectionRequest,
    image_keys: list[str],
    current_user: User = Depends(get_current_user),
) -> TaskStatusResponse:
    """Submit a batch inspection job (async via Celery). Returns task ID for polling."""
    task = run_batch_inspection.delay(
        user_id=current_user.id,
        image_keys=image_keys,
        model_version=request.model_version,
        confidence_threshold=request.confidence_threshold,
    )
    return TaskStatusResponse(task_id=task.id, status="PENDING")


@router.get("/task/{task_id}", response_model=TaskStatusResponse)
async def get_task_status(task_id: str) -> TaskStatusResponse:
    """Check the status of an async inspection task."""
    from celery.result import AsyncResult

    from app.core.celery_app import celery_app

    result = AsyncResult(task_id, app=celery_app)
    return TaskStatusResponse(
        task_id=task_id,
        status=result.state,
        result=result.result if result.ready() else None,
        error=str(result.info) if result.failed() else None,
    )


@router.get("/history")
async def list_inspections(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    """List inspection history for the current user."""
    offset = (page - 1) * page_size

    result = await db.execute(
        select(InspectionSession)
        .where(InspectionSession.user_id == current_user.id)
        .order_by(InspectionSession.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    sessions = result.scalars().all()

    total_result = await db.execute(
        select(InspectionSession).where(InspectionSession.user_id == current_user.id)
    )
    total = len(total_result.scalars().all())

    return {
        "items": sessions,
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/{session_id}")
async def get_inspection(
    session_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Get a specific inspection session with all defects."""
    result = await db.execute(
        select(InspectionSession).where(
            InspectionSession.id == session_id,
            InspectionSession.user_id == current_user.id,
        )
    )
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Inspection not found")
    return {"session": session, "defects": session.defects}
