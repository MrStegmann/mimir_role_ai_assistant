"""Protected /admin/documents/* endpoints for manual CRUD and atomic Qdrant/MongoDB sync."""

from __future__ import annotations

import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile, status
from loguru import logger

from dmai_agent.api.admin_auth import get_current_admin
from dmai_agent.api.schemas import (
    DocumentDetailResponse,
    DocumentSummary,
    DocumentUpdateRequest,
)
from dmai_agent.persistence.csv_catalog_store import load_csv_manifest
from dmai_agent.rag.chunkers import (
    chunk_markdown_file,
    chunk_text_file,
    normalize_doc_id,
)
from dmai_agent.rag.schemas import ChunkUnit, DocumentRecord

MAX_DOCUMENT_BYTES = 5 * 1024 * 1024  # 5 MB
ALLOWED_EXTENSIONS = {".md", ".txt", ".csv"}

router = APIRouter(
    prefix="/admin/documents",
    tags=["admin-documents"],
    dependencies=[Depends(get_current_admin)],
)


def _sanitize_filename(raw_name: str | None) -> tuple[str, Literal["md", "txt", "csv"]]:
    if not raw_name or not raw_name.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Nombre de archivo vacío o inválido.",
        )
    if "\x00" in raw_name or any(ord(ch) < 32 for ch in raw_name):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El nombre de archivo contiene caracteres no permitidos.",
        )
    if ".." in raw_name or "/" in raw_name or "\\" in raw_name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El nombre de archivo no puede contener rutas relativas ni separadores.",
        )

    cleaned = Path(raw_name.strip()).name
    if not cleaned or cleaned.startswith("."):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Nombre de archivo inválido.",
        )

    ext = Path(cleaned).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Formato no permitido. Solo se aceptan archivos .md, .txt o .csv.",
        )

    file_type: Literal["md", "txt", "csv"] = ext.lstrip(".")  # type: ignore[assignment]
    return cleaned, file_type


def _decode_utf8(raw_bytes: bytes) -> str:
    try:
        return raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El archivo debe estar codificado en UTF-8 válido.",
        ) from exc


def _chunk_file(
    file_path: Path,
    file_type: Literal["md", "txt"],
    max_chars: int,
    *,
    canonical_doc_id: str | None = None,
    canonical_filename: str | None = None,
) -> list[ChunkUnit]:
    if file_type == "txt":
        chunks = chunk_text_file(file_path, max_chars=max_chars)
    else:
        chunks = chunk_markdown_file(file_path, max_chars=max_chars)
    if canonical_doc_id is None and canonical_filename is None:
        return chunks
    normalized: list[ChunkUnit] = []
    for chunk in chunks:
        payload_updates: dict[str, object] = {}
        if canonical_doc_id is not None:
            payload_updates["doc_id"] = canonical_doc_id
        if canonical_filename is not None and chunk.payload.fuente.startswith(file_path.name):
            payload_updates["fuente"] = canonical_filename + chunk.payload.fuente[len(file_path.name) :]
        new_payload = chunk.payload.model_copy(update=payload_updates)
        normalized.append(chunk.model_copy(update={"payload": new_payload}))
    return normalized


async def _sync_csv_document(
    runtime: object,
    *,
    doc_id: str,
    filename: str,
    file_path: Path,
) -> DocumentRecord:
    """Upload CSV rows directly into MongoDB (never Qdrant) and update DocumentRegistry."""
    csv_store = getattr(runtime, "csv_store", None)
    if csv_store is None:
        raise RuntimeError("CsvCatalogStore no está inicializado en el runtime.")
    corpus_sync = getattr(runtime, "corpus_sync")
    # Ensure no stale vectors for this CSV remain in Qdrant
    try:
        corpus_sync.store.delete_by_doc_id(doc_id)
    except Exception:
        pass
    manifest_by_file, _ = load_csv_manifest(file_path.parent)
    meta = await csv_store.import_csv_file(
        file_path,
        manifest_entry=manifest_by_file.get(filename),
    )
    record = DocumentRecord(
        doc_id=doc_id,
        filename=filename,
        file_type="csv",
        status="indexed",
        chunk_count=int(meta.get("row_count", 0)),
        updated_at=datetime.now(timezone.utc),
        error_message=None,
    )
    await corpus_sync.registry.upsert_record(record)
    return record


def _resolve_contained_path(manual_dir: Path, filename: str) -> Path:
    """Resolve filename strictly inside manual_dir, blocking path traversal and symlink escapes."""
    base_dir = manual_dir.resolve()
    candidate = (base_dir / filename).resolve()
    if not candidate.is_relative_to(base_dir) or candidate == base_dir:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ruta de archivo no permitida.",
        )
    return candidate


def _write_atomic_text(target_path: Path, content: str) -> Path:
    """Write content to a temp file in the same directory and return its path for atomic os.replace."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(target_path.parent), prefix=".tmp_dmai_")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise
    return tmp_path


def _emit_document_audit(
    *,
    action: Literal["create", "update", "delete"],
    admin_username: str,
    doc_id: str,
    filename: str,
    file_type: Literal["md", "txt", "csv"],
    outcome: Literal["success", "failed"],
    reason: str | None = None,
) -> None:
    """Emit structured admin_document_audit record without raw exception messages."""
    logger.bind(
        event="admin_document_audit",
        action=action,
        admin_username=admin_username,
        doc_id=doc_id,
        filename=filename,
        file_type=file_type,
        outcome=outcome,
        reason=reason,
    ).info("admin_document_audit")


def _to_summary(record: DocumentRecord, manual_dir: Path) -> DocumentSummary:
    file_path = manual_dir / record.filename
    size_bytes = file_path.stat().st_size if file_path.exists() and file_path.is_file() else None
    return DocumentSummary(
        doc_id=record.doc_id,
        filename=record.filename,
        file_type=record.file_type,
        status=record.status,
        chunk_count=record.chunk_count,
        updated_at=record.updated_at,
        error_message=record.error_message,
        size_bytes=size_bytes,
    )


@router.get("", response_model=list[DocumentSummary])
async def list_documents(request: Request) -> list[DocumentSummary]:
    """List manual documents with Qdrant/MongoDB synchronization status."""
    runtime = request.app.state.runtime
    manual_dir: Path = runtime.settings.manual_dir
    records = await runtime.corpus_sync.registry.list_records()
    summaries_by_id: dict[str, DocumentSummary] = {
        rec.doc_id: _to_summary(rec, manual_dir) for rec in records
    }

    # Include any untracked valid manual files present on disk
    if manual_dir.exists() and manual_dir.is_dir():
        for file_path in manual_dir.iterdir():
            if not file_path.is_file() or file_path.suffix.lower() not in ALLOWED_EXTENSIONS:
                continue
            try:
                doc_id = normalize_doc_id(file_path.name)
            except ValueError:
                continue
            if doc_id not in summaries_by_id:
                ext: Literal["md", "txt", "csv"] = file_path.suffix.lower().lstrip(".")  # type: ignore[assignment]
                stat = file_path.stat()
                summaries_by_id[doc_id] = DocumentSummary(
                    doc_id=doc_id,
                    filename=file_path.name,
                    file_type=ext,
                    status="error",
                    chunk_count=0,
                    updated_at=datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc),
                    error_message="Pendiente de indexación",
                    size_bytes=stat.st_size,
                )

    return sorted(summaries_by_id.values(), key=lambda item: item.filename.lower())


@router.post("/upload", response_model=DocumentSummary, status_code=status.HTTP_201_CREATED)
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    admin_username: str = Depends(get_current_admin),
) -> DocumentSummary:
    """Upload a new .md, .txt, or .csv file (<= 5 MB), reject duplicates (409), and index into Qdrant."""
    runtime = request.app.state.runtime
    manual_dir: Path = runtime.settings.manual_dir

    filename, file_type = _sanitize_filename(file.filename)
    try:
        doc_id = normalize_doc_id(filename)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Nombre de archivo inválido.",
        ) from exc

    raw_bytes = await file.read(MAX_DOCUMENT_BYTES + 1)
    if len(raw_bytes) > MAX_DOCUMENT_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="El archivo supera el límite máximo de 5 MB.",
        )
    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El archivo está vacío.",
        )

    decoded_text = _decode_utf8(raw_bytes)
    if not decoded_text.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El archivo no contiene texto indexable.",
        )

    manual_dir.mkdir(parents=True, exist_ok=True)
    target_path = _resolve_contained_path(manual_dir, filename)
    existing_record = await runtime.corpus_sync.registry.get_record(doc_id)
    if target_path.exists() or existing_record is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"El documento '{filename}' ({doc_id}) ya existe. Edítelo desde el listado.",
        )

    tmp_path = _write_atomic_text(target_path, decoded_text)
    if file_type == "csv":
        try:
            os.replace(tmp_path, target_path)
            record = await _sync_csv_document(
                runtime,
                doc_id=doc_id,
                filename=filename,
                file_path=target_path,
            )
        except Exception as exc:
            tmp_path.unlink(missing_ok=True)
            target_path.unlink(missing_ok=True)
            _emit_document_audit(
                action="create",
                admin_username=admin_username,
                doc_id=doc_id,
                filename=filename,
                file_type=file_type,
                outcome="failed",
                reason="csv_sync_failed",
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="No se pudo completar la carga del archivo CSV.",
            ) from exc
        _emit_document_audit(
            action="create",
            admin_username=admin_username,
            doc_id=doc_id,
            filename=filename,
            file_type=file_type,
            outcome="success",
        )
        return _to_summary(record, manual_dir)

    try:
        chunks = _chunk_file(
            tmp_path,
            file_type,
            runtime.settings.chunk_max_chars,
            canonical_doc_id=doc_id,
            canonical_filename=filename,
        )
    except Exception as exc:
        tmp_path.unlink(missing_ok=True)
        _emit_document_audit(
            action="create",
            admin_username=admin_username,
            doc_id=doc_id,
            filename=filename,
            file_type=file_type,
            outcome="failed",
            reason="chunking_failed",
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No se pudo procesar el contenido del archivo.",
        ) from exc

    try:
        record = await runtime.corpus_sync.reindex_document(
            doc_id=doc_id,
            filename=filename,
            file_type=file_type,
            chunks=chunks,
        )
        os.replace(tmp_path, target_path)
    except Exception as exc:
        tmp_path.unlink(missing_ok=True)
        _emit_document_audit(
            action="create",
            admin_username=admin_username,
            doc_id=doc_id,
            filename=filename,
            file_type=file_type,
            outcome="failed",
            reason="indexing_failed",
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="No se pudo indexar el documento en este momento.",
        ) from exc

    _emit_document_audit(
        action="create",
        admin_username=admin_username,
        doc_id=doc_id,
        filename=filename,
        file_type=file_type,
        outcome="success",
    )
    return _to_summary(record, manual_dir)


@router.get("/{doc_id}", response_model=DocumentDetailResponse)
async def get_document_detail(doc_id: str, request: Request) -> DocumentDetailResponse:
    """Retrieve document metadata and UTF-8 content for the Backoffice editor."""
    runtime = request.app.state.runtime
    manual_dir: Path = runtime.settings.manual_dir
    record = await runtime.corpus_sync.registry.get_record(doc_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Documento '{doc_id}' no encontrado.",
        )

    file_path = _resolve_contained_path(manual_dir, record.filename)
    if not file_path.exists() or not file_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Archivo físico '{record.filename}' no encontrado en el manual.",
        )

    content = file_path.read_text(encoding="utf-8-sig")
    summary = _to_summary(record, manual_dir)
    return DocumentDetailResponse(**summary.model_dump(), content=content)


@router.put("/{doc_id}", response_model=DocumentSummary)
async def update_document(
    doc_id: str,
    payload: DocumentUpdateRequest,
    request: Request,
    admin_username: str = Depends(get_current_admin),
) -> DocumentSummary:
    """Save edited document content and atomically reindex in Qdrant without duplicate vectors."""
    runtime = request.app.state.runtime
    manual_dir: Path = runtime.settings.manual_dir
    record = await runtime.corpus_sync.registry.get_record(doc_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Documento '{doc_id}' no encontrado.",
        )

    if len(payload.content.encode("utf-8")) > MAX_DOCUMENT_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="El contenido supera el límite máximo de 5 MB.",
        )

    manual_dir.mkdir(parents=True, exist_ok=True)
    file_path = _resolve_contained_path(manual_dir, record.filename)
    tmp_path = _write_atomic_text(file_path, payload.content)
    previous_content = file_path.read_text(encoding="utf-8") if file_path.exists() and file_path.is_file() else None

    if record.file_type == "csv":
        try:
            os.replace(tmp_path, file_path)
            updated = await _sync_csv_document(
                runtime,
                doc_id=record.doc_id,
                filename=record.filename,
                file_path=file_path,
            )
        except Exception as exc:
            tmp_path.unlink(missing_ok=True)
            if previous_content is not None:
                rollback_tmp = _write_atomic_text(file_path, previous_content)
                os.replace(rollback_tmp, file_path)
            _emit_document_audit(
                action="update",
                admin_username=admin_username,
                doc_id=record.doc_id,
                filename=record.filename,
                file_type=record.file_type,
                outcome="failed",
                reason="csv_sync_failed",
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="No se pudo actualizar el archivo CSV en este momento.",
            ) from exc
        _emit_document_audit(
            action="update",
            admin_username=admin_username,
            doc_id=record.doc_id,
            filename=record.filename,
            file_type=record.file_type,
            outcome="success",
        )
        return _to_summary(updated, manual_dir)

    try:
        chunks = _chunk_file(
            tmp_path,
            record.file_type,
            runtime.settings.chunk_max_chars,
            canonical_doc_id=record.doc_id,
            canonical_filename=record.filename,
        )
        updated = await runtime.corpus_sync.reindex_document(
            doc_id=record.doc_id,
            filename=record.filename,
            file_type=record.file_type,
            chunks=chunks,
        )
        os.replace(tmp_path, file_path)
    except Exception as exc:
        tmp_path.unlink(missing_ok=True)
        _emit_document_audit(
            action="update",
            admin_username=admin_username,
            doc_id=record.doc_id,
            filename=record.filename,
            file_type=record.file_type,
            outcome="failed",
            reason="indexing_failed",
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="No se pudo reindexar el documento en este momento.",
        ) from exc

    _emit_document_audit(
        action="update",
        admin_username=admin_username,
        doc_id=record.doc_id,
        filename=record.filename,
        file_type=record.file_type,
        outcome="success",
    )
    return _to_summary(updated, manual_dir)


@router.delete("/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    doc_id: str,
    request: Request,
    admin_username: str = Depends(get_current_admin),
) -> Response:
    """Permanently delete physical file, MongoDB record, and Qdrant points for doc_id with audit logging."""
    runtime = request.app.state.runtime
    manual_dir: Path = runtime.settings.manual_dir
    record = await runtime.corpus_sync.registry.get_record(doc_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Documento '{doc_id}' no encontrado.",
        )

    file_path = _resolve_contained_path(manual_dir, record.filename)
    try:
        await runtime.corpus_sync.delete_document(doc_id)
        if record.file_type == "csv" and getattr(runtime, "csv_store", None) is not None:
            await runtime.csv_store.delete_csv_collection(doc_id)
        if file_path.exists() and file_path.is_file():
            file_path.unlink()
    except Exception as exc:
        _emit_document_audit(
            action="delete",
            admin_username=admin_username,
            doc_id=record.doc_id,
            filename=record.filename,
            file_type=record.file_type,
            outcome="failed",
            reason="delete_failed",
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="No se pudo eliminar el documento en este momento.",
        ) from exc

    _emit_document_audit(
        action="delete",
        admin_username=admin_username,
        doc_id=record.doc_id,
        filename=record.filename,
        file_type=record.file_type,
        outcome="success",
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
