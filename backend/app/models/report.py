"""Inspection report model."""


from datetime import datetime, timezone
from enum import Enum
from typing import Optional, Any
from uuid import uuid4

from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy import JSON
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class ReportFormat(str, Enum):
    PDF = "pdf"
    EXCEL = "excel"
    MARKDOWN = "markdown"


class ReportStatus(str, Enum):
    GENERATING = "generating"
    COMPLETED = "completed"
    FAILED = "failed"


class InspectionReport(Base, TimestampMixin):
    __tablename__ = "inspection_reports"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    uuid: Mapped[str] = mapped_column(
        UUID(as_uuid=False), default=lambda: str(uuid4()), unique=True, nullable=False, index=True
    )

    # Ownership
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)

    # Report details
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    report_type: Mapped[str] = mapped_column(
        String(64), nullable=False
    )  # single_defect, batch, shift_summary
    format: Mapped[ReportFormat] = mapped_column(default=ReportFormat.PDF, nullable=False)
    status: Mapped[ReportStatus] = mapped_column(default=ReportStatus.GENERATING, nullable=False)

    # Storage
    storage_key: Mapped[Optional[str]] = mapped_column(String(512))  # MinIO key for the generated file
    file_size: Mapped[Optional[int]] = mapped_column(Integer)

    # Content
    template_name: Mapped[Optional[str]] = mapped_column(String(128))
    report_data: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, default=dict)

    # Related inspections
    inspection_ids: Mapped[Optional[list[int]]] = mapped_column(JSON, default=list)

    # Error
    error_message: Mapped[Optional[str]] = mapped_column(Text)

    def __repr__(self) -> str:
        return f"<InspectionReport(title='{self.title}', format='{self.format}', status='{self.status}')>"
