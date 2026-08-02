"""Celery tasks for async CV inference (single and batch)."""
from typing import Optional


import logging

from app.core.celery_app import celery_app
from app.core.database import async_session_factory

logger = logging.getLogger(__name__)


@celery_app.task(bind=True, max_retries=3, default_retry_delay=30)
def run_single_inspection(self, user_id: int, image_key: str, model_version: Optional[str] = None, confidence_threshold: float = 0.5) -> dict:
    """Run defect detection on a single image (async).

    This is used as a fallback for very large images or when the
    synchronous endpoint would timeout.
    """
    import asyncio

    async def _run():
        from app.services.cv_service import CVService
        from app.core.storage import get_storage

        storage = get_storage()
        cv = CVService(model_version=model_version)

        # Download image
        image_data = storage.download_file(image_key)

        # Run inference
        result = cv.detect(image_data, confidence_threshold=confidence_threshold)

        # Annotate and upload
        annotated = cv.annotate_image(image_data, result["defects"])
        import uuid
        annotated_key = f"inspections/{user_id}/annotated/{uuid.uuid4()}.jpg"
        storage.upload_file(annotated, annotated_key, "image/jpeg")
        result["annotated_key"] = annotated_key

        # Save to database
        from app.models.inspection import InspectionSession, InspectionStatus
        from app.models.defect import DefectRecord, DefectSeverity

        async with async_session_factory() as db:
            session = InspectionSession(
                user_id=user_id,
                original_image_key=image_key,
                annotated_image_key=annotated_key,
                image_width=result["image_width"],
                image_height=result["image_height"],
                status=InspectionStatus.COMPLETED,
                model_version=result["model_version"],
                processing_time_ms=result["processing_time_ms"],
                total_defects=len(result["defects"]),
                critical_count=sum(1 for d in result["defects"] if d["severity"] == "critical"),
                major_count=sum(1 for d in result["defects"] if d["severity"] == "major"),
                minor_count=sum(1 for d in result["defects"] if d["severity"] == "minor"),
            )
            db.add(session)
            await db.flush()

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

            await db.commit()
            return {"session_id": session.id, "total_defects": len(result["defects"])}

    return asyncio.run(_run())


@celery_app.task(bind=True, max_retries=2, default_retry_delay=60)
def run_batch_inspection(self, user_id: int, image_keys: list[str], model_version: Optional[str] = None, confidence_threshold: float = 0.5) -> dict:
    """Run defect detection on multiple images (async batch).

    Returns summary of all inspections.
    """
    results = []
    for image_key in image_keys:
        try:
            result = run_single_inspection.delay(user_id, image_key, model_version, confidence_threshold)
            results.append({"image_key": image_key, "task_id": result.id, "status": "submitted"})
        except Exception as e:
            results.append({"image_key": image_key, "error": str(e)})

    return {
        "total_images": len(image_keys),
        "submitted": len([r for r in results if "task_id" in r]),
        "failed": len([r for r in results if "error" in r]),
        "tasks": results,
    }
