"""Knowledge Base API endpoints for RAG document management."""


from typing import Optional, Any

from fastapi import APIRouter, Depends, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_role
from app.core.database import get_db
from app.core.storage import StorageService, get_storage
from app.models.knowledge_document import DocumentStatus, KnowledgeDocument
from app.models.user import User

router = APIRouter()


def _extract_text_sync(content: bytes, file_type: str) -> str:
    """Extract text from various file formats (no Celery dependency)."""
    if file_type in ("txt", "md", "html", "htm"):
        text = content.decode("utf-8", errors="replace")
        if file_type in ("html", "htm"):
            try:
                from bs4 import BeautifulSoup
                soup = BeautifulSoup(text, "html.parser")
                for tag in soup(["script", "style", "nav", "footer", "header"]):
                    tag.decompose()
                text = soup.get_text(separator="\n", strip=True)
            except ImportError:
                pass
        return text

    elif file_type == "pdf":
        try:
            import io
            import PyPDF2
            reader = PyPDF2.PdfReader(io.BytesIO(content))
            return "\n\n".join(page.extract_text() or "" for page in reader.pages)
        except ImportError:
            return content.decode("utf-8", errors="replace")

    elif file_type == "docx":
        try:
            import io
            from docx import Document
            doc = Document(io.BytesIO(content))
            parts = [p.text for p in doc.paragraphs if p.text.strip()]
            for table in doc.tables:
                for row in table.rows:
                    t = " | ".join(c.text.strip() for c in row.cells if c.text.strip())
                    if t:
                        parts.append(t)
            return "\n\n".join(parts)
        except ImportError:
            return ""

    elif file_type == "pptx":
        try:
            import io
            from pptx import Presentation
            prs = Presentation(io.BytesIO(content))
            slides = []
            for i, slide in enumerate(prs.slides, 1):
                parts = [f"--- Slide {i} ---"]
                for shape in slide.shapes:
                    if shape.has_text_frame:
                        for para in shape.text_frame.paragraphs:
                            if para.text.strip():
                                parts.append(para.text.strip())
                    if shape.has_table:
                        for row in shape.table.rows:
                            t = " | ".join(c.text.strip() for c in row.cells if c.text.strip())
                            if t:
                                parts.append(t)
                if len(parts) > 1:
                    slides.append("\n".join(parts))
            return "\n\n".join(slides)
        except ImportError:
            return ""

    return content.decode("utf-8", errors="replace")


async def _index_doc_sync(doc) -> tuple[str, int]:
    """Index a document synchronously. Returns (status, chunk_count)."""
    from app.services.knowledge_service import KnowledgeService
    from app.core.storage import get_storage

    storage = get_storage()
    raw = storage.download_file(doc.storage_key)
    text = _extract_text_sync(raw, doc.file_type)

    if not text.strip():
        return "failed", 0

    ks = KnowledgeService()
    meta = {
        "title": (doc.title or ""),
        "filename": (doc.filename or ""),
        "category": (doc.category or ""),
        "file_type": doc.file_type,
    }
    chunk_count = ks.index_document(doc.uuid, text, metadata=meta)
    return "indexed", chunk_count


@router.post("/upload")
async def upload_document(
    file: UploadFile,
    title: Optional[str] = None,
    category: Optional[str] = None,
    current_user: User = Depends(require_role("admin", "quality_manager")),
    db: AsyncSession = Depends(get_db),
    storage: StorageService = Depends(get_storage),
) -> dict[str, Any]:
    """Upload a document to the knowledge base. Supports PDF, Word, PPT, Markdown, TXT, HTML."""
    ALLOWED_TYPES = {
        "application/pdf": "pdf",
        "text/markdown": "md",
        "text/plain": "txt",
        "text/html": "html",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation": "pptx",
    }
    file_type = ALLOWED_TYPES.get(file.content_type or "")
    if not file_type:
        raise HTTPException(status_code=400, detail=f"Unsupported file type: {file.content_type}")

    contents = await file.read()
    if len(contents) > 20 * 1024 * 1024:  # 20MB
        raise HTTPException(status_code=400, detail="File too large (max 20MB)")

    import uuid
    from datetime import datetime, timezone

    object_key = f"knowledge/{datetime.now(timezone.utc).strftime('%Y/%m')}/{uuid.uuid4()}.{file_type}"

    storage.upload_file(contents, object_key, content_type=file.content_type or "application/octet-stream")

    doc_title = title or file.filename or "Untitled"
    doc = KnowledgeDocument(
        filename=file.filename or "untitled",
        title=doc_title,
        description=None,
        file_type=file_type,
        file_size=len(contents),
        storage_key=object_key,
        category=category,
    )
    db.add(doc)
    await db.commit()
    await db.refresh(doc)

    # Index synchronously
    try:
        status, chunk_count = await _index_doc_sync(doc)
        doc.status = DocumentStatus.INDEXED if status == "indexed" else DocumentStatus.FAILED
        doc.chunk_count = chunk_count
        if status == "failed":
            doc.error_message = "No text extracted from document"
    except Exception as e:
        doc.status = DocumentStatus.FAILED
        doc.error_message = str(e)[:500]

    await db.commit()
    await db.refresh(doc)

    return {
        "id": doc.id,
        "uuid": doc.uuid,
        "title": doc.title,
        "status": doc.status.value,
        "file_type": doc.file_type,
    }


@router.get("/documents")
async def list_documents(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    page: int = 1,
    page_size: int = 20,
    category: Optional[str] = None,
) -> dict[str, Any]:
    """List knowledge base documents."""
    offset = (page - 1) * page_size

    query = select(KnowledgeDocument)
    if category:
        query = query.where(KnowledgeDocument.category == category)
    query = query.order_by(KnowledgeDocument.updated_at.desc()).offset(offset).limit(page_size)

    result = await db.execute(query)
    docs = result.scalars().all()

    total_query = select(KnowledgeDocument)
    if category:
        total_query = total_query.where(KnowledgeDocument.category == category)
    total_result = await db.execute(total_query)
    total = len(total_result.scalars().all())

    return {
        "items": [
            {
                "id": d.id,
                "uuid": d.uuid,
                "filename": d.filename,
                "title": d.title,
                "file_type": d.file_type,
                "file_size": d.file_size,
                "status": d.status.value,
                "chunk_count": d.chunk_count,
                "category": d.category,
                "created_at": d.created_at.isoformat() if d.created_at else None,
                "updated_at": d.updated_at.isoformat() if d.updated_at else None,
            }
            for d in docs
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.delete("/documents/{doc_id}")
async def delete_document(
    doc_id: int,
    current_user: User = Depends(require_role("admin", "quality_manager")),
    db: AsyncSession = Depends(get_db),
    storage: StorageService = Depends(get_storage),
) -> dict[str, str]:
    """Delete a document from the knowledge base."""
    result = await db.execute(select(KnowledgeDocument).where(KnowledgeDocument.id == doc_id))
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    # Delete from vector store
    try:
        from app.services.knowledge_service import KnowledgeService
        ks = KnowledgeService()
        ks.delete_document(doc.uuid)
    except Exception:
        pass  # Best effort

    # Delete from storage
    storage.delete_file(doc.storage_key)
    await db.delete(doc)
    await db.flush()

    return {"message": "Document deleted"}


@router.post("/documents/{doc_id}/reindex")
async def reindex_document(
    doc_id: int,
    current_user: User = Depends(require_role("admin", "quality_manager")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Re-index a document in the vector store."""
    result = await db.execute(select(KnowledgeDocument).where(KnowledgeDocument.id == doc_id))
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    from app.tasks.maintenance_tasks import index_document
    index_document.delay(doc.id)

    return {"message": "Re-indexing started"}


@router.post("/search")
async def search_knowledge(
    query: str,
    top_k: int = 5,
    category: Optional[str] = None,
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Search the knowledge base using hybrid retrieval."""
    try:
        from app.services.knowledge_service import KnowledgeService
        ks = KnowledgeService()
        results = ks.search(query, top_k=top_k, category_filter=category)
        return {"query": query, "results": results}
    except ImportError:
        return {"query": query, "results": [], "message": "Knowledge service initializing..."}
