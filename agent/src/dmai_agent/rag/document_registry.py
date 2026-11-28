"""MongoDB 'documents' collection registry via motor (User Story 4 - T020)."""

from __future__ import annotations

from typing import Any

from loguru import logger
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import ASCENDING
from pymongo.errors import PyMongoError

from dmai_agent.concurrency.write_serializer import WriteSerializer
from dmai_agent.rag.schemas import DocumentRecord


class DocumentRegistry:
    """Async repository over MongoDB 'documents' collection accessed via MONGO_URI and MONGODB_DB."""

    def __init__(
        self,
        uri: str | None = None,
        db_name: str | None = None,
        client: Any | None = None,
        collection: Any | None = None,
        server_selection_timeout_ms: int = 5000,
        write_serializer: WriteSerializer | None = None,
    ) -> None:
        resolved_db = (db_name or "dmai_characters").strip() or "dmai_characters"
        self.uri = (uri or "").strip()
        self.db_name = resolved_db
        self.write_serializer = write_serializer or WriteSerializer()
        self._owns_client = False
        self._client: Any | None = None
        self._indexes_ensured = False

        if collection is not None:
            self.collection = collection
        elif client is not None:
            self._client = client
            self.collection = client[resolved_db]["documents"]
        else:
            if not self.uri:
                raise ValueError(
                    "MONGO_URI es obligatorio cuando no se inyecta un cliente o colección MongoDB."
                )
            self._client = AsyncIOMotorClient(
                self.uri,
                serverSelectionTimeoutMS=server_selection_timeout_ms,
                connectTimeoutMS=server_selection_timeout_ms,
            )
            self._owns_client = True
            self.collection = self._client[resolved_db]["documents"]

    @staticmethod
    def _serialize(record: DocumentRecord) -> dict[str, Any]:
        validated = DocumentRecord.model_validate(record)
        return validated.model_dump(mode="python")

    @staticmethod
    def _deserialize(raw: dict[str, Any]) -> DocumentRecord:
        clean = {k: v for k, v in raw.items() if k != "_id"}
        return DocumentRecord.model_validate(clean)

    async def ensure_indexes(self) -> bool:
        """Idempotently ensure unique ascending index 'uq_doc_id' on doc_id."""
        try:
            await self.collection.create_index(
                [("doc_id", ASCENDING)],
                unique=True,
                name="uq_doc_id",
            )
            self._indexes_ensured = True
            return True
        except PyMongoError as exc:
            logger.warning(f"No se pudo asegurar el índice uq_doc_id en MongoDB 'documents': {exc}")
            return False

    async def upsert_record(self, record: DocumentRecord) -> None:
        """Insert or update a DocumentRecord atomically by doc_id in MongoDB 'documents'."""
        async with self.write_serializer.write():
            if not self._indexes_ensured:
                await self.ensure_indexes()
            payload = self._serialize(record)
            await self.collection.update_one(
                {"doc_id": payload["doc_id"]},
                {"$set": payload},
                upsert=True,
            )

    async def delete_record(self, doc_id: str) -> bool:
        """Remove a DocumentRecord by doc_id from MongoDB 'documents'; returns True if removed."""
        async with self.write_serializer.write():
            result = await self.collection.delete_one({"doc_id": doc_id})
            return bool(getattr(result, "deleted_count", 0) > 0)

    async def get_record(self, doc_id: str) -> DocumentRecord | None:
        """Retrieve a DocumentRecord by doc_id from MongoDB 'documents'."""
        found = await self.collection.find_one({"doc_id": doc_id})
        if not found:
            return None
        return self._deserialize(dict(found))

    async def list_records(self) -> list[DocumentRecord]:
        """List all DocumentRecord entries in MongoDB 'documents' ordered by doc_id ascending."""
        cursor = self.collection.find({}).sort("doc_id", ASCENDING)
        records: list[DocumentRecord] = []
        async for item in cursor:
            records.append(self._deserialize(dict(item)))
        return sorted(records, key=lambda r: r.doc_id)

    def close(self) -> None:
        """Close owned AsyncIOMotorClient if created internally."""
        if self._owns_client and self._client is not None:
            try:
                self._client.close()
            except Exception:
                pass
            finally:
                self._client = None
