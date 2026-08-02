"""Inspection schemas."""


from datetime import datetime
from typing import Optional, Any

from pydantic import BaseModel, Field


class DefectDetection(BaseModel):
    """Single defect detection result."""

    model_config = {"extra": "allow"}

    defect_type: str
    severity: str  # critical, major, minor
    confidence: float = Field(ge=0.0, le=1.0)
    description: Optional[str] = None
    bbox: dict[str, float]  # {x, y, w, h} normalized
    method: Optional[str] = None  # Detection method: YOLO, 边缘检测, 暗区分析, 纹理分析


class InspectionRequest(BaseModel):
    """Inspection request for a single image."""

    model_version: Optional[str] = None
    confidence_threshold: float = Field(default=0.5, ge=0.0, le=1.0)
    metadata: Optional[dict[str, Any]] = None


class InspectionResponse(BaseModel):
    """Inspection result response."""

    id: int
    uuid: str
    status: str
    original_image_url: str
    annotated_image_url: Optional[str] = None
    image_width: Optional[int] = None
    image_height: Optional[int] = None
    total_defects: int
    critical_count: int
    major_count: int
    minor_count: int
    defects: list[DefectDetection]
    processing_time_ms: Optional[int] = None
    model_version: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class BatchInspectionRequest(BaseModel):
    """Batch inspection request."""

    model_version: Optional[str] = None
    confidence_threshold: float = Field(default=0.5, ge=0.0, le=1.0)


class TaskStatusResponse(BaseModel):
    """Celery task status response."""

    task_id: str
    status: str
    result: Optional[Any] = None
    error: Optional[str] = None
