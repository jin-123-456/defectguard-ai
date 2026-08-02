"""Knowledge document model for RAG knowledge base."""


from datetime import datetime, timezone
from enum import Enum
from typing import Optional, Any
from uuid import uuid4

from sqlalchemy import Integer, String, Text
from sqlalchemy import JSON
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class DocumentStatus(str, Enum):
    PROCESSING = "processing"
    INDEXED = "indexed"
    FAILED = "failed"


class KnowledgeDocument(Base, TimestampMixin):
    __tablename__ = "knowledge_documents"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    uuid: Mapped[str] = mapped_column(
        UUID(as_uuid=False), default=lambda: str(uuid4()), unique=True, nullable=False, index=True
    )

    # Document info
    filename: Mapped[str] = mapped_column(String(512), nullable=False)
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    file_type: Mapped[str] = mapped_column(String(32), nullable=False)  # pdf, txt, md
    file_size: Mapped[int] = mapped_column(Integer, default=0)

    # Storage
    storage_key: Mapped[str] = mapped_column(String(512))  # MinIO object key

    # Processing status
    status: Mapped[DocumentStatus] = mapped_column(
        default=DocumentStatus.PROCESSING, nullable=False
    )
    chunk_count: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[Optional[str]] = mapped_column(Text)

    # Metadata for retrieval filtering
    category: Mapped[Optional[str]] = mapped_column(String(128))
    tags: Mapped[Optional[list[str]]] = mapped_column(JSON, default=list)
    metadata_json: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, default=dict)

    def __repr__(self) -> str:
        return f"<KnowledgeDocument(title='{self.title}', status='{self.status}')>"
