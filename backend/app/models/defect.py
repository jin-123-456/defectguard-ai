"""Defect record model for storing detected defects."""


from datetime import datetime, timezone
from enum import Enum
from typing import Optional, TYPE_CHECKING, Any
from uuid import uuid4

from sqlalchemy import Float, ForeignKey, Integer, String, Text
from sqlalchemy import JSON
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.inspection import InspectionSession


class DefectSeverity(str, Enum):
    CRITICAL = "critical"
    MAJOR = "major"
    MINOR = "minor"


class DefectRecord(Base, TimestampMixin):
    __tablename__ = "defect_records"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    uuid: Mapped[str] = mapped_column(
        UUID(as_uuid=False), default=lambda: str(uuid4()), unique=True, nullable=False, index=True
    )

    # Foreign key to inspection session
    inspection_id: Mapped[int] = mapped_column(ForeignKey("inspection_sessions.id"), nullable=False, index=True)

    # Defect details
    defect_type: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    severity: Mapped[DefectSeverity] = mapped_column(default=DefectSeverity.MINOR, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)

    # Bounding box (normalized coordinates 0-1)
    bbox_x: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_y: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_w: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_h: Mapped[float] = mapped_column(Float, nullable=False)

    # Image metadata
    image_key: Mapped[Optional[str]] = mapped_column(String(512))  # MinIO object key
    annotated_image_key: Mapped[Optional[str]] = mapped_column(String(512))

    # Additional metadata
    metadata_json: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, default=dict)

    # Relationship (string reference avoids circular import)
    inspection: Mapped["InspectionSession"] = relationship(
        "InspectionSession", back_populates="defects"
    )

    @property
    def bbox_dict(self) -> dict[str, float]:
        return {"x": self.bbox_x, "y": self.bbox_y, "w": self.bbox_w, "h": self.bbox_h}

    def __repr__(self) -> str:
        return f"<DefectRecord(type='{self.defect_type}', severity='{self.severity}', confidence={self.confidence:.2f})>"
