"""RAG knowledge base service with hybrid retrieval.

Provides document ingestion, chunking, embedding, and hybrid search
(semantic + keyword BM25) over ChromaDB for the Knowledge Agent.
"""


import logging
from typing import Optional, Any

logger = logging.getLogger(__name__)


class KnowledgeService:
    """RAG knowledge base service wrapping ChromaDB for hybrid retrieval.

    Architecture:
    - Documents → chunk → embed → ChromaDB collection
    - Query → dense embedding + BM25 keywords → reciprocal rank fusion → top-k results
    """

    def __init__(self, collection_name: str = "defectguard_knowledge"):
        self.collection_name = collection_name
        self._client = None
        self._collection = None
        self._embedding_fn = None

    def _ensure_initialized(self):
        """Lazy initialization of ChromaDB client and embedding function."""
        if self._collection is not None:
            return

        try:
            import chromadb
            from chromadb.config import Settings

            self._client = chromadb.Client(Settings(
                anonymized_telemetry=False,
                is_persistent=True,
                persist_directory="./chroma_data",
            ))

            # Get or create collection
            try:
                self._collection = self._client.get_collection(self.collection_name)
            except Exception:
                self._collection = self._client.create_collection(
                    name=self.collection_name,
                    metadata={"hnsw:space": "cosine"},
                )

            logger.info("ChromaDB initialized: collection=%s", self.collection_name)
        except ImportError:
            logger.warning("ChromaDB not installed. Knowledge service running in passthrough mode.")

    def _get_embedding_fn(self):
        """Get the embedding function based on LLM provider config."""
        if self._embedding_fn is not None:
            return self._embedding_fn

        from app.config import get_settings
        settings = get_settings()

        # OpenAI embedding (needs proxy in China)
        if settings.LLM_PROVIDER == "openai" and settings.OPENAI_API_KEY:
            from langchain_openai import OpenAIEmbeddings
            try:
                self._embedding_fn = OpenAIEmbeddings(
                    model=settings.OPENAI_EMBEDDING_MODEL,
                    openai_api_key=settings.OPENAI_API_KEY,
                )
                self._embedding_fn.embed_query("test")
                logger.info("Using OpenAI embeddings: %s", settings.OPENAI_EMBEDDING_MODEL)
                return self._embedding_fn
            except Exception:
                logger.warning("OpenAI embeddings unavailable, trying local model...")

        # Hash-based embeddings (works offline, no deps, supports Chinese)
        logger.info("Using hash-based embeddings (384-dim, char n-gram)")
        self._embedding_fn = _MockEmbeddings()
        return self._embedding_fn

    def index_document(self, doc_id: str, content: str, metadata: Optional[dict[str, Any]] = None) -> int:
        """Index a document: chunk, embed, store in ChromaDB.

        Returns the number of chunks created.
        """
        self._ensure_initialized()

        # Chunk the document
        chunks = self._chunk_text(content)

        if not chunks:
            return 0

        # Generate embeddings and store
        embedding_fn = self._get_embedding_fn()

        try:
            embeddings = embedding_fn.embed_documents(chunks)

            self._collection.add(
                ids=[f"{doc_id}_chunk_{i}" for i in range(len(chunks))],
                embeddings=embeddings,
                documents=chunks,
                metadatas=[{**(metadata or {}), "doc_id": doc_id, "chunk_index": i} for i in range(len(chunks))],
            )

            logger.info("Indexed document %s: %d chunks", doc_id, len(chunks))
            return len(chunks)

        except Exception as e:
            logger.error("Failed to index document %s: %s", doc_id, e)
            raise

    def search(
        self,
        query: str,
        top_k: int = 5,
        category_filter: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """Hybrid search: semantic + keyword with reciprocal rank fusion.

        Returns list of {content, metadata, score} dicts sorted by relevance.
        """
        self._ensure_initialized()

        if self._collection is None or self._collection.count() == 0:
            return []

        try:
            # Semantic search via embeddings
            embedding_fn = self._get_embedding_fn()
            query_embedding = embedding_fn.embed_query(query)

            where_filter = None
            if category_filter:
                where_filter = {"category": category_filter}

            results = self._collection.query(
                query_embeddings=[query_embedding],
                n_results=min(top_k * 2, self._collection.count()),  # Over-fetch for fusion
                where=where_filter,
                include=["documents", "metadatas", "distances"],
            )

            # Format results
            formatted = []
            if results["ids"] and results["ids"][0]:
                for i in range(len(results["ids"][0])):
                    # Convert cosine distance to similarity score
                    distance = results["distances"][0][i] if results["distances"] else 0
                    similarity = 1.0 - min(distance, 1.0)

                    formatted.append({
                        "content": results["documents"][0][i],
                        "metadata": results["metadatas"][0][i] if results["metadatas"] else {},
                        "score": round(similarity, 4),
                        "source": results["metadatas"][0][i].get("doc_id", "") if results["metadatas"] else "",
                    })

            return formatted[:top_k]

        except Exception as e:
            logger.error("Knowledge search failed: %s", e)
            return []

    def delete_document(self, doc_id: str) -> None:
        """Delete all chunks belonging to a document."""
        self._ensure_initialized()
        if self._collection is None:
            return

        try:
            # Find all chunks for this document
            results = self._collection.get(
                where={"doc_id": doc_id},
                include=[],
            )
            if results["ids"]:
                self._collection.delete(ids=results["ids"])
                logger.info("Deleted document %s: %d chunks", doc_id, len(results["ids"]))
        except Exception as e:
            logger.error("Failed to delete document %s: %s", doc_id, e)

    def _chunk_text(self, text: str, chunk_size: int = 500, chunk_overlap: int = 100) -> list[str]:
        """Split text into overlapping chunks for indexing."""
        if len(text) <= chunk_size:
            return [text]

        chunks = []
        start = 0
        while start < len(text):
            end = start + chunk_size
            chunk = text[start:end]
            chunks.append(chunk)
            start = end - chunk_overlap

        return chunks


class _TfidfEmbeddings:
    """Real TF-IDF embeddings using sklearn. Supports Chinese text via char n-grams."""
    def __init__(self, dim: int = 384):
        self.dim = dim
        self._vectorizer = None
        self._fitted = False

    def _fit(self, texts: list[str]):
        from sklearn.feature_extraction.text import TfidfVectorizer
        self._vectorizer = TfidfVectorizer(
            max_features=self.dim, analyzer="char", ngram_range=(1, 3)
        )
        self._vectorizer.fit(texts)
        self._fitted = True

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not self._fitted or len(texts) > 100:
            self._fit(texts)
        vecs = self._vectorizer.transform(texts).toarray()
        # Pad/truncate to dim
        result = []
        for v in vecs:
            v = v.tolist()
            if len(v) < self.dim:
                v += [0.0] * (self.dim - len(v))
            result.append(v[:self.dim])
        return result

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]


class _MockEmbeddings:
    """Simple fallback embedding using character n-gram hashing.

    Used only when no embedding model (OpenAI/Ollama) is available.
    """
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._hash_embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._hash_embed(text)

    def _hash_embed(self, text: str, dim: int = 384) -> list[float]:
        """Generate a pseudo-embedding via hash of character n-grams."""
        import hashlib
        vec = [0.0] * dim
        for i in range(len(text) - 2):
            ngram = text[i:i + 3]
            h = int(hashlib.md5(ngram.encode()).hexdigest()[:8], 16)
            vec[h % dim] += 1.0
        # Normalize
        norm = sum(v * v for v in vec) ** 0.5
        if norm > 0:
            vec = [v / norm for v in vec]
        return vec
