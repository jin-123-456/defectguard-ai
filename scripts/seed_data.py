"""Seed the database with sample data for development and testing.

Usage: python scripts/seed_data.py
"""

import asyncio
import logging
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)


async def seed():
    """Seed database with demo data: admin user, sample inspections, knowledge docs."""
    from app.core.database import async_session_factory
    from app.core.security import hash_password
    from app.models.user import User, UserRole
    from app.models.defect import DefectRecord, DefectSeverity
    from app.models.inspection import InspectionSession, InspectionStatus
    from sqlalchemy import select

    async with async_session_factory() as db:
        # Check if already seeded
        result = await db.execute(select(User).where(User.username == "admin"))
        if result.scalar_one_or_none():
            logger.info("Database already seeded. Skipping.")
            return

        logger.info("🌱 Seeding database...")

        # Users
        admin = User(
            username="admin",
            email="admin@defectguard.ai",
            hashed_password=hash_password("admin123"),
            full_name="System Admin",
            role=UserRole.ADMIN,
        )
        inspector = User(
            username="inspector",
            email="inspector@defectguard.ai",
            hashed_password=hash_password("inspect123"),
            full_name="Quality Inspector Zhang",
            role=UserRole.INSPECTOR,
        )
        db.add_all([admin, inspector])
        await db.flush()

        # Sample inspection
        session = InspectionSession(
            user_id=inspector.id,
            original_image_key="demo/sample_product.jpg",
            annotated_image_key="demo/sample_product_annotated.jpg",
            image_width=1920,
            image_height=1080,
            status=InspectionStatus.COMPLETED,
            model_version="yolov8n",
            processing_time_ms=450,
            total_defects=2,
            critical_count=0,
            major_count=1,
            minor_count=1,
        )
        db.add(session)
        await db.flush()

        # Sample defects
        defect1 = DefectRecord(
            inspection_id=session.id,
            defect_type="scratch",
            severity=DefectSeverity.MAJOR,
            confidence=0.87,
            description="Surface scratch on top panel, 15mm length, not exposing substrate",
            bbox_x=0.35,
            bbox_y=0.42,
            bbox_w=0.12,
            bbox_h=0.04,
        )
        defect2 = DefectRecord(
            inspection_id=session.id,
            defect_type="discoloration",
            severity=DefectSeverity.MINOR,
            confidence=0.72,
            description="Minor color variation near edge connector",
            bbox_x=0.78,
            bbox_y=0.15,
            bbox_w=0.06,
            bbox_h=0.06,
        )
        db.add_all([defect1, defect2])
        await db.commit()

        logger.info("✓ Seeded:")
        logger.info("  - 2 users (admin/admin123, inspector/inspect123)")
        logger.info("  - 1 sample inspection session")
        logger.info("  - 2 sample defect records")
        logger.info("")


if __name__ == "__main__":
    asyncio.run(seed())
