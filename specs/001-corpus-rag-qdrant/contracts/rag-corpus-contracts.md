# Internal Service Contracts: `001-corpus-rag-qdrant`

**Feature**: `001-corpus-rag-qdrant` | **Date**: 2026-11-27

Este sprint define la infraestructura interna de preparación del corpus, indexación en Qdrant conectado siempre por URI y búsqueda híbrida en `agent/src/dmai_agent/rag/`, sincronizada con la colección `documents` en MongoDB conectado siempre por URI (sin TinyDB).

## 1. Settings Contract (`pydantic-settings`)

Ubicación: `agent/src/dmai_agent/config.py`

```python
class Settings(BaseSettings):
    qdrant_uri: str  # QDRANT_URI (alias QDRANT_URL)
    qdrant_api: str | None = None  # QDRANT_API opcional (alias QDRANT_API_KEY)
    qdrant_collection: str
    mongo_uri: str  # MONGO_URI (alias MONGODB_URI)
    mongodb_db: str  # MONGODB_DB
    manual_dir: Path
    embedding_model_name: str
    embedding_device: str
    chunk_max_chars: int
    rag_top_k: int
    rag_score_threshold: float | None
    qdrant_upsert_batch_size: int
```

*Nota de seguridad*: Todas las URIs y claves de conexión se cargan desde `.env` mediante `pydantic-settings`; nunca se codifican URIs privadas ni claves reales en el código ni en las especificaciones.

## 2. Structural Chunking Contract

Ubicación: `agent/src/dmai_agent/rag/chunkers.py`

```python
def normalize_doc_id(filename: str) -> str:
    """Derives normalized ASCII lowercase doc_id from filename stem."""

def chunk_markdown_file(file_path: Path, max_chars: int = 1800) -> list[ChunkUnit]:
    """Splits a Markdown or plain-text manual file by heading hierarchy or paragraphs while keeping tables and stat blocks intact."""

def chunk_csv_file(file_path: Path) -> list[ChunkUnit]:
    """Converts each valid UTF-8 CSV row into a self-contained key-value ChunkUnit."""

def chunk_manual_directory(manual_dir: Path, max_chars: int = 1800) -> dict[str, list[ChunkUnit]]:
    """Processes all .md, .txt, and .csv files in manual_dir, returning chunks grouped by doc_id."""
```

**Invariants**:
- Todas las unidades devueltas han superado la validación de `ChunkUnit` / `ChunkPayload`.
- Ninguna tabla Markdown ni bloque de estadísticas cercado se divide entre dos `ChunkUnit`.
- Cada fila válida de CSV produce exactamente un `ChunkUnit`.

## 3. Embedding Provider Contract

Ubicación: `agent/src/dmai_agent/rag/embeddings.py`

```python
@dataclass(frozen=True)
class HybridEmbedding:
    dense: list[float]
    sparse_indices: list[int]
    sparse_values: list[float]

class EmbeddingProvider(Protocol):
    def embed_documents(self, texts: Sequence[str]) -> list[HybridEmbedding]: ...
    def embed_query(self, text: str) -> HybridEmbedding: ...
```

## 4. Qdrant URI Client, Collection & Hybrid Retriever Contract

Ubicación: `agent/src/dmai_agent/rag/qdrant_store.py` y `agent/src/dmai_agent/rag/retriever.py`

```python
def build_qdrant_client(qdrant_uri: str, qdrant_api: str | None = None) -> QdrantClient:
    """Instantiates QdrantClient against QDRANT_URI (with optional QDRANT_API and check_compatibility=False), or ':memory:' in isolated tests."""

class QdrantCorpusStore:
    def ensure_collection(self) -> None:
        """Idempotently creates the collection (dense + sparse) and payload indexes (doc_id, tipo, categoria)."""

    def delete_by_doc_id(self, doc_id: str) -> None:
        """Deletes all points matching doc_id (no-op if none exist)."""

    def upsert_chunks(
        self,
        chunks: Sequence[ChunkUnit],
        embeddings: Sequence[HybridEmbedding],
        batch_size: int = 64,
    ) -> None:
        """Upserts validated chunks and their hybrid vectors in batches."""

class HybridRetriever:
    def search(
        self,
        query: str,
        filters: SearchFilter | None = None,
        limit: int | None = None,
        score_threshold: float | None = None,
    ) -> list[SearchResult]:
        """Executes dense + sparse Prefetch with RRF fusion, applies optional filters and score_threshold, logs evaluated scores, and returns [] if none qualify."""
```

## 5. Atomic Document Sync & MongoDB Registry Contract

Ubicación: `agent/src/dmai_agent/rag/document_registry.py` y `agent/src/dmai_agent/rag/sync_service.py`

```python
class DocumentRegistry:
    def __init__(
        self,
        uri: str | None = None,
        db_name: str | None = None,
        client: Any | None = None,
        collection: Any | None = None,
    ) -> None: ...
    async def ensure_indexes(self) -> bool: ...
    async def upsert_record(self, record: DocumentRecord) -> None: ...
    async def delete_record(self, doc_id: str) -> bool: ...
    async def get_record(self, doc_id: str) -> DocumentRecord | None: ...
    async def list_records(self) -> list[DocumentRecord]: ...

class CorpusSyncService:
    async def reindex_document(
        self,
        doc_id: str,
        filename: str,
        file_type: Literal["md", "txt", "csv"],
        chunks: Sequence[ChunkUnit],
    ) -> DocumentRecord:
        """Deletes prior Qdrant points for doc_id, embeds and batch-upserts new chunks, and records status='indexed' (or status='error' on failure) in MongoDB 'documents'."""

    async def delete_document(self, doc_id: str) -> None:
        """Removes all Qdrant points and MongoDB 'documents' record for doc_id."""
```
