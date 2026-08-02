"""Inspection session model."""


from datetime import datetime, timezone
from enum import Enum
from typing import Optional, TYPE_CHECKING, Any
from uuid import uuid4

from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy import JSON
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.defect import DefectRecord
    from app.models.user import User


class InspectionStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class InspectionSession(Base, TimestampMixin):
    __tablename__ = "inspection_sessions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    uuid: Mapped[str] = mapped_column(
        UUID(as_uuid=False), default=lambda: str(uuid4()), unique=True, nullable=False, index=True
    )

    # Ownership
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)

    # Image info
    original_image_key: Mapped[str] = mapped_column(String(512), nullable=False)
    annotated_image_key: Mapped[Optional[str]] = mapped_column(String(512))
    image_width: Mapped[Optional[int]] = mapped_column(Integer)
    image_height: Mapped[Optional[int]] = mapped_column(Integer)

    # Processing status
    status: Mapped[InspectionStatus] = mapped_column(
        default=InspectionStatus.PENDING, nullable=False
    )
    model_version: Mapped[Optional[str]] = mapped_column(String(64))
    processing_time_ms: Mapped[Optional[int]] = mapped_column(Integer)
    error_message: Mapped[Optional[str]] = mapped_column(Text)

    # Summary
    total_defects: Mapped[int] = mapped_column(default=0, nullable=False)
    critical_count: Mapped[int] = mapped_column(default=0)
    major_count: Mapped[int] = mapped_column(default=0)
    minor_count: Mapped[int] = mapped_column(default=0)

    # Metadata
    metadata_json: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, default=dict)

    # Relationships
    user: Mapped["User"] = relationship(back_populates="inspections")
    defects: Mapped[list["DefectRecord"]] = relationship(
        back_populates="inspection", lazy="selectin", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<InspectionSession(id={self.id}, status='{self.status}', defects={self.total_defects})>"
