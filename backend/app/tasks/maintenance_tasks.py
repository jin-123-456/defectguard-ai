"""Celery periodic maintenance tasks."""


import logging

from app.core.celery_app import celery_app

logger = logging.getLogger(__name__)


async def index_document_direct(doc_id: int) -> int:
    """Index a knowledge document into ChromaDB synchronously (no Celery).

    Used in development mode where Celery is mocked.
    Returns the number of chunks created.
    """
    from app.core.database import async_session_factory
    from app.models.knowledge_document import KnowledgeDocument, DocumentStatus
    from app.services.knowledge_service import KnowledgeService
    from app.core.storage import get_storage
    from sqlalchemy import select

    async with async_session_factory() as db:
        result = await db.execute(select(KnowledgeDocument).where(KnowledgeDocument.id == doc_id))
        doc = result.scalar_one_or_none()
        if not doc:
            raise ValueError(f"Document {doc_id} not found")

        # Download file content
        storage = get_storage()
        content_bytes = storage.download_file(doc.storage_key)

        # Extract text based on file type
        text = _extract_text(content_bytes, doc.file_type)

        if not text.strip():
            raise ValueError(f"No text extracted from document {doc_id} (type={doc.file_type})")

        # Index into vector store
        ks = KnowledgeService()
        chunk_count = ks.index_document(
            doc.uuid,
            text,
            metadata={
                "title": doc.title,
                "filename": doc.filename,
                "category": doc.category,
                "file_type": doc.file_type,
            },
        )

        doc.status = DocumentStatus.INDEXED
        doc.chunk_count = chunk_count
        await db.commit()

        logger.info("Document %s indexed: %d chunks", doc_id, chunk_count)
        return chunk_count


@celery_app.task
def cleanup_expired_sessions() -> dict:
    """Clean up expired user sessions from Redis."""
    logger.info("Running expired session cleanup...")
    # Placeholder for session cleanup logic
    return {"cleaned": 0}


@celery_app.task
def cleanup_temp_files() -> dict:
    """Clean up temporary files older than 24 hours."""
    logger.info("Running temp file cleanup...")
    # Placeholder for temp file cleanup
    return {"cleaned": 0}


@celery_app.task(bind=True, max_retries=3, default_retry_delay=30)
def index_document(self, doc_id: int) -> dict:
    """Index a knowledge document into ChromaDB."""
    import asyncio

    async def _run():
        from app.core.database import async_session_factory
        from app.models.knowledge_document import KnowledgeDocument, DocumentStatus
        from app.services.knowledge_service import KnowledgeService
        from app.core.storage import get_storage
        from sqlalchemy import select

        async with async_session_factory() as db:
            result = await db.execute(select(KnowledgeDocument).where(KnowledgeDocument.id == doc_id))
            doc = result.scalar_one_or_none()
            if not doc:
                raise ValueError(f"Document {doc_id} not found")

            try:
                # Download file content
                storage = get_storage()
                content_bytes = storage.download_file(doc.storage_key)

                # Extract text based on file type
                text = _extract_text(content_bytes, doc.file_type)

                # Index into vector store
                ks = KnowledgeService()
                chunk_count = ks.index_document(
                    doc.uuid,
                    text,
                    metadata={
                        "title": doc.title,
                        "filename": doc.filename,
                        "category": doc.category,
                        "file_type": doc.file_type,
                    },
                )

                doc.status = DocumentStatus.INDEXED
                doc.chunk_count = chunk_count
                await db.commit()

                logger.info("Document %s indexed: %d chunks", doc_id, chunk_count)
                return {"doc_id": doc_id, "chunks": chunk_count}

            except Exception as e:
                logger.exception("Document indexing failed: %s", doc_id)
                doc.status = DocumentStatus.FAILED
                doc.error_message = str(e)
                await db.commit()
                raise

    return asyncio.run(_run())


def _extract_text(content: bytes, file_type: str) -> str:
    """Extract text content from various file formats."""
    if file_type in ("txt", "md", "html", "htm"):
        text = content.decode("utf-8", errors="replace")
        if file_type in ("html", "htm"):
            try:
                from bs4 import BeautifulSoup
                soup = BeautifulSoup(text, "html.parser")
                # Remove script/style elements
                for tag in soup(["script", "style", "nav", "footer", "header"]):
                    tag.decompose()
                text = soup.get_text(separator="\n", strip=True)
            except ImportError:
                pass  # Return raw HTML text
        return text

    elif file_type == "pdf":
        try:
            import io
            import PyPDF2
            reader = PyPDF2.PdfReader(io.BytesIO(content))
            return "\n\n".join(page.extract_text() or "" for page in reader.pages)
        except ImportError:
            logger.warning("PyPDF2 not installed. Returning raw text.")
            return content.decode("utf-8", errors="replace")

    elif file_type == "docx":
        try:
            import io
            from docx import Document
            doc = Document(io.BytesIO(content))
            paragraphs = []
            for para in doc.paragraphs:
                if para.text.strip():
                    paragraphs.append(para.text)
            # Also extract text from tables
            for table in doc.tables:
                for row in table.rows:
                    row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                    if row_text:
                        paragraphs.append(row_text)
            return "\n\n".join(paragraphs)
        except ImportError:
            logger.warning("python-docx not installed. Returning empty.")
            return ""

    elif file_type == "pptx":
        try:
            import io
            from pptx import Presentation
            prs = Presentation(io.BytesIO(content))
            slides_text = []
            for i, slide in enumerate(prs.slides, 1):
                slide_parts = [f"--- 幻灯片 {i} ---"]
                for shape in slide.shapes:
                    if shape.has_text_frame:
                        for para in shape.text_frame.paragraphs:
                            if para.text.strip():
                                slide_parts.append(para.text.strip())
                # Also extract table text
                if shape.has_table:
                    table = shape.table
                    for row in table.rows:
                        row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                        if row_text:
                            slide_parts.append(row_text)
                if len(slide_parts) > 1:
                    slides_text.append("\n".join(slide_parts))
            return "\n\n".join(slides_text)
        except ImportError:
            logger.warning("python-pptx not installed. Returning empty.")
            return ""

    return content.decode("utf-8", errors="replace")
