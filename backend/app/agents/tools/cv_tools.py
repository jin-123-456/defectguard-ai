"""CV tools for the Inspector Agent — YOLOv8 inference and image annotation.

These are LangChain Tool definitions that the Inspector Agent can call
during its execution. They wrap the CVService methods.
"""


import logging
from typing import Optional, Any


logger = logging.getLogger(__name__)


def yolo_defect_detect(
    image_key: str,
    confidence_threshold: float = 0.5,
    model_version: str = "yolov8n",
) -> dict[str, Any]:
    """Run YOLOv8 defect detection on an uploaded image.

    Detects common industrial surface defects including scratches, cracks,
    dents, discoloration, missing components, and misalignment.

    Args:
        image_key: The storage key of the uploaded image (from /api/v1/inspections/upload)
        confidence_threshold: Minimum confidence threshold (0.0 to 1.0). Default 0.5.
        model_version: YOLO model version to use. Default 'yolov8n'.

    Returns:
        Dict with 'defects' list, each containing: defect_type, severity,
        confidence, description, bbox (normalized coordinates).
    """
    from app.core.storage import get_storage
    from app.services.cv_service import CVService

    storage = get_storage()
    cv = CVService(model_version=model_version)

    image_data = storage.download_file(image_key)
    result = cv.detect(image_data, confidence_threshold=confidence_threshold)

    logger.info(
        "YOLO detection complete: %d defects found in %s",
        len(result["defects"]),
        image_key,
    )

    return result


def annotate_defect_image(
    image_key: str,
    defects: list[dict[str, Any]],
) -> str:
    """Draw bounding boxes and labels on a defect image.

    Args:
        image_key: The original image's storage key
        defects: List of defect dicts from yolo_defect_detect output

    Returns:
        Storage key of the annotated image
    """
    import uuid

    from app.core.storage import get_storage
    from app.services.cv_service import CVService

    storage = get_storage()
    cv = CVService()

    image_data = storage.download_file(image_key)
    annotated = cv.annotate_image(image_data, defects)

    annotated_key = f"annotated/{uuid.uuid4()}.jpg"
    storage.upload_file(annotated, annotated_key, "image/jpeg")

    return annotated_key


def get_defect_statistics(
    defect_type: Optional[str] = None,
    days: int = 30,
) -> dict[str, Any]:
    """Get historical defect statistics for trend analysis.

    Args:
        defect_type: Optional filter by defect type (e.g., 'scratch', 'crack')
        days: Number of days to look back. Default 30.

    Returns:
        Dict with total count, severity distribution, and trend data.
    """
    import asyncio

    async def _query():
        from datetime import datetime, timedelta, timezone

        from sqlalchemy import func, select

        from app.core.database import async_session_factory
        from app.models.defect import DefectRecord

        start_date = datetime.now(timezone.utc) - timedelta(days=days)

        async with async_session_factory() as db:
            query = select(
                DefectRecord.defect_type,
                DefectRecord.severity,
                func.count(DefectRecord.id),
            ).where(DefectRecord.created_at >= start_date)

            if defect_type:
                query = query.where(DefectRecord.defect_type == defect_type)

            query = query.group_by(DefectRecord.defect_type, DefectRecord.severity)

            result = await db.execute(query)
            rows = result.all()

            stats = {}
            for row in rows:
                dtype, severity, count = row
                if dtype not in stats:
                    stats[dtype] = {}
                stats[dtype][severity] = count

            return {"period_days": days, "defect_type_filter": defect_type, "statistics": stats}

    return asyncio.run(_query())
