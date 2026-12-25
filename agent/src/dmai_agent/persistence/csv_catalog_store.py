"""Async MongoDB store for structured CSV manual files (one collection per CSV file)."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import unicodedata
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

import yaml
from loguru import logger
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import ASCENDING
from pymongo.errors import PyMongoError

from dmai_agent.concurrency.write_serializer import WriteSerializer
from dmai_agent.rag.chunkers import normalize_doc_id
from dmai_agent.rag.metadata import infer_categoria, infer_tipo

CSV_METADATA_COLLECTION = "csv_catalog_metadata"
CSV_MANIFEST_NAME = "_manifest.csv_meta.yaml"
UNIFIED_SPELLS_COLLECTION = "spells"
UNIFIED_RASGOS_COLLECTION = "rasgos"
UNIFIED_RASGOS_DOC_IDS = frozenset({"rasgos_positivos", "rasgos_negativos"})
DUPLICATE_SPELL_DOC_IDS = frozenset({"grimorio_de_hechizos_de_elune"})
SUPERSEDED_CATALOG_IDS = frozenset({"magic_runes", "catalogo_runas_magicas"})
SUPERSEDED_RUNE_DOC_IDS = SUPERSEDED_CATALOG_IDS
EXCLUDED_CSV_DIRS = frozenset({"archive"})
NON_ACTIVE_STATUSES = frozenset({"draft", "superseded", "quarantined"})

SPELLS_ESCUELA_VALUES = frozenset(
    {
        "arcano",
        "chi",
        "elemental",
        "elune",
        "luz_sagrada",
        "naturaleza",
        "nigromancia",
        "sombras",
        "vil",
    }
)
RUNES_DOMINIO_VALUES = SPELLS_ESCUELA_VALUES
RUNES_ESCUELA_VALUES = frozenset(
    {
        "agua",
        "aire",
        "arcano",
        "chi",
        "elune",
        "fuego",
        "luz_sagrada",
        "naturaleza",
        "nigromancia",
        "sombras",
        "tierra",
        "vil",
    }
)


@dataclass(frozen=True)
class CanonicalCatalogSchema:
    """Declarative schema and match-mode registry for a canonical CSV catalog."""

    collection: str
    status: Literal["active", "draft"]
    exact_columns: frozenset[str]
    multivalue_token_columns: dict[str, str]
    free_text_columns: frozenset[str]
    controlled_enums: dict[str, frozenset[str]]

    @property
    def all_columns(self) -> frozenset[str]:
        return (
            self.exact_columns
            | frozenset(self.multivalue_token_columns.keys())
            | self.free_text_columns
        )

    def match_mode(self, col_name: str) -> tuple[str, str | None]:
        """Return (mode, delimiter) where mode is 'exact', 'multivalue_token', or 'free_text'."""
        norm = _strip_accents(col_name.strip().lower())
        if norm in self.multivalue_token_columns:
            return "multivalue_token", self.multivalue_token_columns[norm]
        if norm in self.exact_columns:
            return "exact", None
        return "free_text", None


CANONICAL_CATALOG_SCHEMAS: dict[str, CanonicalCatalogSchema] = {
    "spells": CanonicalCatalogSchema(
        collection="spells",
        status="active",
        exact_columns=frozenset(
            {
                "id",
                "escuela",
                "utilidad",
                "es_sanacion",
                "tipo_hechizo",
                "ranuras_hechizo",
                "recurso_tipo",
                "coste_recurso",
                "acciones",
                "ataque_oportunidad",
                "canalizable",
                "turnos",
                "enfriamiento",
            }
        ),
        multivalue_token_columns={"etiquetas": "|"},
        free_text_columns=frozenset({"nombre", "efecto", "descripcion"}),
        controlled_enums={"escuela": SPELLS_ESCUELA_VALUES},
    ),
    "skills": CanonicalCatalogSchema(
        collection="skills",
        status="active",
        exact_columns=frozenset(
            {
                "id",
                "atributo",
                "talento",
                "tipo",
                "utilidad",
                "es_sanacion",
                "ranuras",
                "acciones",
                "ataque_oportunidad",
                "duracion_turnos",
                "enfriamiento",
            }
        ),
        multivalue_token_columns={"etiquetas": "|"},
        free_text_columns=frozenset({"nombre", "descripcion", "efecto"}),
        controlled_enums={},
    ),
    "runes": CanonicalCatalogSchema(
        collection="runes",
        status="active",
        exact_columns=frozenset(
            {
                "id",
                "escuela",
                "dominio",
                "tipo",
                "utilidad",
                "es_sanacion",
                "recurso",
            }
        ),
        multivalue_token_columns={"etiquetas": "|"},
        free_text_columns=frozenset(
            {
                "nombre",
                "activacion",
                "descripcion_base",
                "preparacion",
                "salvacion",
                "image_url",
                "trazado_tipo_1",
                "trazado_tipo_2",
                "trazado_tipo_3",
                "trazado_tipo_4",
                "escalado_tipo_1",
                "escalado_tipo_2",
                "escalado_tipo_3",
                "escalado_tipo_4",
            }
        ),
        controlled_enums={
            "escuela": RUNES_ESCUELA_VALUES,
            "dominio": RUNES_DOMINIO_VALUES,
        },
    ),
    "rasgos": CanonicalCatalogSchema(
        collection="rasgos",
        status="active",
        exact_columns=frozenset({"id", "polaridad", "niveles_max", "tipo_escala"}),
        multivalue_token_columns={"incompatible_ids": ";"},
        free_text_columns=frozenset({"nombre", "incompatibilidades", "descripcion"}),
        controlled_enums={},
    ),
    "heroics_examples": CanonicalCatalogSchema(
        collection="heroics_examples",
        status="draft",
        exact_columns=frozenset(
            {
                "id",
                "personaje",
                "tipo",
                "acciones_coste",
                "accion_tipo",
                "enfriamiento_valor",
                "enfriamiento_unidad",
            }
        ),
        multivalue_token_columns={"iconos_trp3": ";"},
        free_text_columns=frozenset({"nombre", "descripcion"}),
        controlled_enums={},
    ),
}

CATEGORIA_ESCUELA_LABELS: dict[str, str] = {
    "magia_arcana": "arcano",
    "elune": "elune",
    "chi": "chi",
    "elemental": "elemental",
    "luz_sagrada": "luz_sagrada",
    "naturaleza": "naturaleza",
    "nigromancia": "nigromancia",
    "sombras": "sombras",
    "magia_vil": "vil",
}
_CATEGORIA_ESCUELA_LABELS = CATEGORIA_ESCUELA_LABELS

_EXACT_BOUNDARY_FILTER_COLUMNS = frozenset({"escuela"})
_MULTIVALUE_LIST_FIELD_MAP: dict[str, str] = {
    "etiquetas": "etiquetas_list",
    "incompatible_ids": "incompatible_ids_list",
    "iconos_trp3": "iconos_trp3_list",
}

# Reserved system collections that a CSV filename must never overwrite.
RESERVED_COLLECTIONS = frozenset(
    {
        "character_sessions",
        "characters",
        "documents",
        "users",
        "admin_sessions",
        "admin_chat_sessions",
        CSV_METADATA_COLLECTION,
    }
)

_DIACRITIC_GROUPS: dict[str, str] = {
    "a": "[aáàäâã]",
    "e": "[eéèëê]",
    "i": "[iíìïî]",
    "o": "[oóòöôõ]",
    "u": "[uúùüû]",
    "n": "[nñ]",
}


_POWER_TIER_RANKS: dict[str, int] = {
    "cataclismo": 5,
    "legendario": 5,
    "epico": 4,
    "potente": 4,
    "avanzado": 4,
    "basico": 3,
    "intermedio": 3,
    "rapido": 2,
    "menor": 2,
    "truco": 1,
}

_NUMBER_RE = re.compile(r"(\d+(?:[.,]\d+)?)")
_DICE_RE = re.compile(r"(\d+)\s*[dD]\s*(\d+)")


def _compute_cell_sort_key(value: Any) -> tuple[int, float, str]:
    """Compute a tier- and numeric-aware sort key for string CSV values."""
    text = str(value or "").strip()
    norm = _strip_accents(text.lower())
    if norm in _POWER_TIER_RANKS:
        return (3, float(_POWER_TIER_RANKS[norm]), norm)
    dice_match = _DICE_RE.search(norm)
    if dice_match:
        count = int(dice_match.group(1))
        sides = int(dice_match.group(2))
        return (2, float(count * sides), norm)
    num_match = _NUMBER_RE.search(norm)
    if num_match:
        try:
            return (1, float(num_match.group(1).replace(",", ".")), norm)
        except ValueError:
            pass
    return (0, 0.0, norm)


_SORT_COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "tipo_hechizo": ("tipo_hechizo",),
    "coste_recurso": ("coste_recurso",),
    "ranuras_hechizo": ("ranuras_hechizo",),
}


def pick_power_sort_columns(columns: list[str]) -> list[str]:
    """Return ordered canonical priority columns for ranking spells by power/cost/slots."""
    col_lookup = {_strip_accents(c.lower()): c for c in columns}
    preferred_keys = (
        "tipo_hechizo",
        "coste_recurso",
        "ranuras_hechizo",
    )
    chosen: list[str] = []
    for key in preferred_keys:
        col = col_lookup.get(key)
        if col and col not in chosen:
            chosen.append(col)
    return chosen


def _strip_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def build_accent_insensitive_regex(
    term: str,
    *,
    word_boundary: bool = False,
    exact: bool = False,
    token_delimiter: str | None = None,
) -> str:
    """Build a safe regex matching term regardless of Spanish accents/case."""
    normalized = _strip_accents(term.strip().lower())
    parts: list[str] = []
    for ch in normalized:
        if ch in _DIACRITIC_GROUPS:
            parts.append(_DIACRITIC_GROUPS[ch])
        else:
            parts.append(re.escape(ch))
    body = "".join(parts)
    if not body:
        return body
    if token_delimiter:
        delim = re.escape(token_delimiter)
        return rf"(?:^|{delim})\s*{body}\s*(?:{delim}|$)"
    if exact:
        return rf"^{body}$"
    if word_boundary:
        return rf"(?<![a-zA-ZáéíóúàèìòùäëïöüâêîôûñÑ0-9]){body}(?![a-zA-ZáéíóúàèìòùäëïöüâêîôûñÑ0-9])"
    return body


def load_csv_manifest(manual_dir: Path) -> tuple[dict[str, dict[str, Any]], set[str]]:
    """Load sidecar _manifest.csv_meta.yaml returning (entries_by_filename, excluded_paths)."""
    manifest_path = manual_dir / CSV_MANIFEST_NAME
    if not manifest_path.exists():
        return {}, set(EXCLUDED_CSV_DIRS)
    try:
        raw = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        logger.warning(f"No se pudo parsear {CSV_MANIFEST_NAME}: {exc}")
        return {}, set(EXCLUDED_CSV_DIRS)
    if not isinstance(raw, dict):
        return {}, set(EXCLUDED_CSV_DIRS)
    by_file: dict[str, dict[str, Any]] = {}
    for entry in raw.get("catalogs") or []:
        if isinstance(entry, dict) and entry.get("file"):
            by_file[str(entry["file"])] = entry
    excluded: set[str] = set(EXCLUDED_CSV_DIRS)
    for item in raw.get("excluded_paths") or []:
        if item:
            excluded.add(str(item).strip("/\\").lower())
    return by_file, excluded


def compute_row_hash(row: Mapping[str, Any]) -> str:
    """Compute a deterministic SHA-256 hash over normalized business fields (excluding _* metadata)."""
    business = {
        str(k): str(v).strip() if v is not None else ""
        for k, v in sorted(row.items())
        if not str(k).startswith("_")
    }
    canonical = json.dumps(business, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return f"sha256:{hashlib.sha256(canonical.encode('utf-8')).hexdigest()}"


def _canonicalize_utilidad_tags(raw_value: Any) -> list[str]:
    text = str(raw_value or "").strip()
    if not text:
        return []
    parts = [re.sub(r"\s+", " ", _strip_accents(p.strip().lower())) for p in text.split("/")]
    return sorted({p for p in parts if p})


def _split_semicolon_list(raw_value: Any) -> list[str]:
    text = str(raw_value or "").strip()
    if not text:
        return []
    return [item.strip() for item in text.split(";") if item.strip()]


def _split_pipe_list(raw_value: Any) -> list[str]:
    text = str(raw_value or "").strip()
    if not text:
        return []
    return [item.strip() for item in text.split("|") if item.strip()]


def derive_csv_collection_name(
    filename: str,
    sample_row: Mapping[str, Any] | None = None,
) -> str:
    """Derive the MongoDB collection name for a CSV file, unifying spells and rasgos."""
    base = normalize_doc_id(filename)
    str_row = {str(k): str(v) for k, v in sample_row.items()} if sample_row else None
    if infer_tipo(base, row=str_row) == "hechizo":
        return UNIFIED_SPELLS_COLLECTION
    if base in UNIFIED_RASGOS_DOC_IDS or infer_tipo(base, row=str_row) == "rasgo":
        return UNIFIED_RASGOS_COLLECTION
    if base in RESERVED_COLLECTIONS:
        return f"csv_{base}"
    return base


def _sanitize_field_name(raw_key: str) -> str:
    cleaned = raw_key.strip()
    if not cleaned:
        return ""
    cleaned = cleaned.replace(".", "_")
    if cleaned.startswith("$"):
        cleaned = f"field_{cleaned.lstrip('$')}"
    if cleaned == "_id":
        cleaned = "row_id"
    return cleaned


def parse_csv_rows(raw_text: str, filename: str) -> tuple[list[str], list[dict[str, Any]]]:
    """Parse UTF-8 CSV text into (columns, row_documents) preserving exact cell text."""
    reader = csv.DictReader(io.StringIO(raw_text))
    raw_headers = reader.fieldnames or []
    header_map: list[tuple[str, str]] = []
    columns: list[str] = []
    seen_cols: set[str] = set()

    for raw_col in raw_headers:
        if raw_col is None:
            continue
        sanitized = _sanitize_field_name(raw_col)
        if not sanitized or sanitized in seen_cols:
            continue
        seen_cols.add(sanitized)
        header_map.append((raw_col, sanitized))
        columns.append(sanitized)

    rows: list[dict[str, Any]] = []
    for row_number, raw_row in enumerate(reader, start=2):
        if not raw_row:
            continue
        doc: dict[str, Any] = {}
        has_value = False
        for raw_col, col_name in header_map:
            raw_val = raw_row.get(raw_col)
            val = raw_val.strip() if isinstance(raw_val, str) else (str(raw_val).strip() if raw_val is not None else "")
            if val:
                has_value = True
            doc[col_name] = val
        if not has_value:
            continue
        doc["_row_number"] = row_number
        doc["_source_file"] = filename
        rows.append(doc)

    return columns, rows


class CsvCatalogStore:
    """Manages one MongoDB collection per CSV file plus a metadata catalog in 'csv_catalog_metadata'."""

    def __init__(
        self,
        uri: str | None = None,
        db_name: str | None = None,
        client: Any | None = None,
        server_selection_timeout_ms: int = 5000,
        write_serializer: WriteSerializer | None = None,
    ) -> None:
        resolved_db = (db_name or "dmai_agent").strip() or "dmai_agent"
        self.uri = (uri or "").strip()
        self.db_name = resolved_db
        self.write_serializer = write_serializer or WriteSerializer()
        self._owns_client = False
        self._client: Any | None = None
        self._indexes_ensured = False

        if client is not None:
            self._client = client
        else:
            if not self.uri:
                raise ValueError(
                    "MONGO_URI es obligatorio cuando no se inyecta un cliente MongoDB."
                )
            self._client = AsyncIOMotorClient(
                self.uri,
                serverSelectionTimeoutMS=server_selection_timeout_ms,
                connectTimeoutMS=server_selection_timeout_ms,
            )
            self._owns_client = True

        self._db = self._client[resolved_db]
        self.metadata_col = self._db[CSV_METADATA_COLLECTION]

    async def ensure_indexes(self) -> bool:
        """Idempotently ensure unique metadata index and composite query indexes on unified collections."""
        try:
            await self.metadata_col.create_index(
                [("doc_id", ASCENDING)],
                unique=True,
                name="uq_csv_doc_id",
            )
            for cname, key_field in (
                (UNIFIED_SPELLS_COLLECTION, "escuela"),
                (UNIFIED_RASGOS_COLLECTION, "polaridad"),
                ("skills", "atributo"),
                ("runes", "escuela"),
                ("heroics_examples", "personaje"),
            ):
                target_col = self._db[cname]
                if hasattr(target_col, "create_index"):
                    await target_col.create_index(
                        [
                            ("_status", ASCENDING),
                            ("_dataset_version", ASCENDING),
                            (key_field, ASCENDING),
                            ("id", ASCENDING),
                        ],
                        name=f"ix_{cname}_status_ver_{key_field}_id",
                    )
            self._indexes_ensured = True
            return True
        except PyMongoError as exc:
            logger.warning(f"No se pudo asegurar índice en '{CSV_METADATA_COLLECTION}': {exc}")
            return False

    async def import_csv_file(
        self,
        file_path: Path,
        *,
        manifest_entry: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Read a CSV file from disk and replace its corresponding MongoDB collection atomically."""
        raw_bytes = file_path.read_bytes()
        checksum_file = f"sha256:{hashlib.sha256(raw_bytes).hexdigest()}"
        raw_text = raw_bytes.decode("utf-8-sig")
        return await self.import_csv_text(
            filename=file_path.name,
            raw_text=raw_text,
            manifest_entry=manifest_entry,
            checksum_file=checksum_file,
        )

    async def import_csv_text(
        self,
        *,
        filename: str,
        raw_text: str,
        manifest_entry: Mapping[str, Any] | None = None,
        checksum_file: str | None = None,
    ) -> dict[str, Any]:
        """Parse CSV text and replace its MongoDB rows (by _doc_id) + metadata entry."""
        doc_id = normalize_doc_id(filename)
        columns, rows = parse_csv_rows(raw_text, filename)
        sample_row = rows[0] if rows else None
        collection_name = derive_csv_collection_name(filename, sample_row=sample_row)

        if collection_name == UNIFIED_SPELLS_COLLECTION and doc_id in DUPLICATE_SPELL_DOC_IDS:
            existing_elune = await self.metadata_col.find_one({"doc_id": "hechizos_de_elune"})
            if existing_elune is not None:
                logger.info(
                    f"CSV duplicado '{filename}' omitido porque 'hechizos_de_elune' ya está cargado en '{UNIFIED_SPELLS_COLLECTION}'."
                )
                return {k: v for k, v in dict(existing_elune).items() if k != "_id"}

        now = datetime.now(timezone.utc)
        now_iso = now.isoformat()
        entry = manifest_entry or {}
        source_id = str(entry.get("doc_id") or doc_id)
        dataset_version = str(entry.get("version") or "1.0")
        status = str(entry.get("status") or "active")
        effective_from = entry.get("effective_from")
        effective_until = entry.get("effective_until")
        category = str(entry.get("category") or infer_categoria(doc_id, row=sample_row))
        resolved_checksum = checksum_file or f"sha256:{hashlib.sha256(raw_text.encode('utf-8')).hexdigest()}"
        batch_id = uuid.uuid4().hex

        if collection_name == UNIFIED_SPELLS_COLLECTION:
            categoria = infer_categoria(doc_id, row=sample_row)
            escuela_col = next((c for c in columns if c.lower() == "escuela"), None)
            if categoria == "general" and escuela_col is None:
                logger.warning(
                    f"CSV de hechizos '{filename}' cayó en categoría 'general'; revisa su clasificación o añade columna 'escuela'.",
                    doc_id=doc_id,
                )
            escuela_label = CATEGORIA_ESCUELA_LABELS.get(categoria, categoria)
            if escuela_col is None:
                escuela_col = "escuela"
                columns = [*columns, escuela_col]
            for row in rows:
                row["_doc_id"] = doc_id
                if not str(row.get(escuela_col) or "").strip():
                    row[escuela_col] = escuela_label
        else:
            for row in rows:
                row["_doc_id"] = doc_id

        row_hashes: list[str] = []
        for row in rows:
            if "utilidad" in row:
                row["utilidad_tags"] = _canonicalize_utilidad_tags(row.get("utilidad"))
            if "etiquetas" in row:
                row["etiquetas_list"] = _split_pipe_list(row.get("etiquetas"))
            if "incompatible_ids" in row:
                row["incompatible_ids_list"] = _split_semicolon_list(row.get("incompatible_ids"))
            if "iconos_trp3" in row:
                row["iconos_trp3_list"] = _split_semicolon_list(row.get("iconos_trp3"))
            rh = compute_row_hash(row)
            row_hashes.append(rh)
            row["_source_id"] = source_id
            row["_batch_id"] = batch_id
            row["_checksum_file"] = resolved_checksum
            row["_row_hash"] = rh
            row["_dataset_version"] = dataset_version
            row["_status"] = status
            row["_effective_from"] = effective_from
            row["_effective_until"] = effective_until
            row["_ingested_at"] = now_iso
            row["_category"] = category

        batch_hash = f"sha256:{hashlib.sha256('|'.join(row_hashes).encode('utf-8')).hexdigest()}"
        for row in rows:
            row["_batch_hash"] = batch_hash

        sample_names: list[str] = []
        if columns:
            primary_col = next(
                (c for c in columns if c.lower() in ("nombre", "rasgo", "name", "hechizo", "habilidad", "titulo")),
                columns[0],
            )
            for row in rows[:8]:
                val = str(row.get(primary_col, "")).strip()
                if val:
                    sample_names.append(val)

        meta_doc: dict[str, Any] = {
            "doc_id": doc_id,
            "source_id": source_id,
            "collection_name": collection_name,
            "filename": filename,
            "category": category,
            "status": status,
            "dataset_version": dataset_version,
            "checksum_file": resolved_checksum,
            "batch_id": batch_id,
            "batch_hash": batch_hash,
            "effective_from": effective_from,
            "effective_until": effective_until,
            "columns": columns,
            "row_count": len(rows),
            "sample_entries": sample_names,
            "updated_at": now,
        }

        async with self.write_serializer.write():
            if not self._indexes_ensured:
                await self.ensure_indexes()

            col = self._db[collection_name]
            await col.delete_many({"_doc_id": doc_id})
            if doc_id == "hechizos_de_elune":
                for dup_id in DUPLICATE_SPELL_DOC_IDS:
                    await col.delete_many({"_doc_id": dup_id})
                    await self.metadata_col.delete_one({"doc_id": dup_id})
            if doc_id == "runes":
                for old_id in SUPERSEDED_RUNE_DOC_IDS:
                    old_col = self._db[old_id]
                    if hasattr(old_col, "drop"):
                        try:
                            await old_col.drop()
                        except Exception:
                            await old_col.delete_many({})
                    else:
                        await old_col.delete_many({"_doc_id": old_id})
                    await self.metadata_col.delete_one({"doc_id": old_id})
            if rows:
                if hasattr(col, "insert_many"):
                    await col.insert_many(rows)
                else:
                    for row in rows:
                        await col.insert_one(row)

            await self.metadata_col.update_one(
                {"doc_id": doc_id},
                {"$set": meta_doc},
                upsert=True,
            )

        logger.info(
            f"CSV '{filename}' cargado en MongoDB colección '{collection_name}' ({len(rows)} filas)",
            doc_id=doc_id,
            collection_name=collection_name,
            row_count=len(rows),
        )
        return meta_doc

    async def delete_csv_collection(self, doc_id: str) -> bool:
        """Remove a CSV's rows (by _doc_id) and its metadata record; drop collection if empty."""
        async with self.write_serializer.write():
            meta = await self.metadata_col.find_one({"doc_id": doc_id})
            collection_name = (
                str(meta["collection_name"])
                if meta and meta.get("collection_name")
                else derive_csv_collection_name(f"{doc_id}.csv")
            )
            col = self._db[collection_name]
            await col.delete_many({"_doc_id": doc_id})

            res = await self.metadata_col.delete_one({"doc_id": doc_id})
            deleted = bool(getattr(res, "deleted_count", 0) > 0)

            remaining = await self.metadata_col.find_one({"collection_name": collection_name})
            if remaining is None and hasattr(col, "drop"):
                try:
                    await col.drop()
                except Exception:
                    await col.delete_many({})
            return deleted

    async def list_collections(self) -> list[dict[str, Any]]:
        """List all registered CSV collections, consolidating shared collections (e.g. 'spells')."""
        try:
            cursor = self.metadata_col.find({}).sort("collection_name", ASCENDING)
            grouped: dict[str, list[dict[str, Any]]] = {}
            async for doc in cursor:
                clean = {k: v for k, v in dict(doc).items() if k != "_id"}
                cname = str(clean.get("collection_name", ""))
                grouped.setdefault(cname, []).append(clean)

            items: list[dict[str, Any]] = []
            for cname, entries in grouped.items():
                if _strip_accents(cname.lower()) in SUPERSEDED_CATALOG_IDS:
                    continue
                if len(entries) == 1:
                    entry = dict(entries[0])
                    if _strip_accents(str(entry.get("doc_id") or "").lower()) in SUPERSEDED_CATALOG_IDS:
                        continue
                    entry.setdefault("source_doc_ids", [entry.get("doc_id")])
                    if not entry.get("status"):
                        schema = CANONICAL_CATALOG_SCHEMAS.get(cname)
                        entry["status"] = schema.status if schema else "active"
                    items.append(entry)
                    continue

                merged_cols: list[str] = []
                seen_cols: set[str] = set()
                sample_entries: list[str] = []
                source_doc_ids: list[str] = []
                filenames: list[str] = []
                total_rows = 0
                latest_updated = None
                statuses: set[str] = set()

                for entry in entries:
                    total_rows += int(entry.get("row_count") or 0)
                    if entry.get("doc_id"):
                        source_doc_ids.append(str(entry["doc_id"]))
                    if entry.get("filename"):
                        filenames.append(str(entry["filename"]))
                    if entry.get("status"):
                        statuses.add(str(entry["status"]))
                    for col_name in entry.get("columns") or []:
                        if col_name not in seen_cols:
                            seen_cols.add(col_name)
                            merged_cols.append(col_name)
                    for sample in entry.get("sample_entries") or []:
                        if len(sample_entries) < 8 and sample not in sample_entries:
                            sample_entries.append(sample)
                    updated_at = entry.get("updated_at")
                    if updated_at is not None and (latest_updated is None or updated_at > latest_updated):
                        latest_updated = updated_at

                merged_status = "active" if "active" in statuses or not statuses else sorted(statuses)[0]
                items.append(
                    {
                        "doc_id": cname,
                        "collection_name": cname,
                        "filename": ", ".join(filenames),
                        "source_doc_ids": source_doc_ids,
                        "columns": merged_cols,
                        "row_count": total_rows,
                        "sample_entries": sample_entries,
                        "status": merged_status,
                        "updated_at": latest_updated,
                    }
                )
            return sorted(items, key=lambda d: str(d.get("collection_name", "")))
        except PyMongoError as exc:
            logger.warning(f"No se pudo listar colecciones CSV en MongoDB: {exc}")
            return []

    async def list_distinct_values(
        self,
        collection_name: str,
        field: str = "escuela",
    ) -> list[str]:
        """Return sorted unique non-empty values for a field in a CSV collection."""
        meta = await self.resolve_collection_metadata(collection_name)
        if meta is None:
            return []
        resolved_name = str(meta["collection_name"])
        columns: list[str] = list(meta.get("columns") or [])
        col_lookup = {_strip_accents(c.lower()): c for c in columns}
        target_field = col_lookup.get(_strip_accents((field or "").strip().lower()))
        if not target_field:
            return []
        try:
            col = self._db[resolved_name]
            if hasattr(col, "distinct") and self._collection_supports_regex(col):
                raw_values = await col.distinct(target_field)
            else:
                cursor = col.find({})
                docs = await cursor.to_list(length=5000)
                raw_values = [doc.get(target_field) for doc in docs if isinstance(doc, Mapping)]
            unique: dict[str, str] = {}
            for val in raw_values:
                if val is None:
                    continue
                cleaned = str(val).strip()
                if cleaned:
                    key = _strip_accents(cleaned.lower())
                    unique.setdefault(key, cleaned)
            return sorted(unique.values(), key=lambda s: _strip_accents(s.lower()))
        except PyMongoError as exc:
            logger.warning(
                f"No se pudieron listar valores distintos de '{target_field}' en '{resolved_name}': {exc}"
            )
            return []

    async def resolve_collection_metadata(self, collection_hint: str) -> dict[str, Any] | None:
        """Resolve a collection name, doc_id, or filename (exact or normalized) to its metadata."""
        if not collection_hint or not collection_hint.strip():
            return None
        raw = collection_hint.strip().lower()
        normalized_hint = _strip_accents(raw).replace(".csv", "").replace("-", "_").replace(" ", "_")
        if normalized_hint in SUPERSEDED_CATALOG_IDS:
            return None
        collections = await self.list_collections()

        # 1. Exact match on collection_name, doc_id, filename, or source_doc_ids
        for meta in collections:
            cname = str(meta.get("collection_name", "")).lower()
            did = str(meta.get("doc_id", "")).lower()
            fname = str(meta.get("filename", "")).lower()
            source_ids = [str(s).lower() for s in (meta.get("source_doc_ids") or [])]
            if (
                raw in (cname, did, fname)
                or normalized_hint in (cname, did)
                or normalized_hint in source_ids
            ):
                return meta

        # 2. Substring match on collection_name / source_doc_ids
        for meta in collections:
            cname = str(meta.get("collection_name", "")).lower()
            source_ids = [str(s).lower() for s in (meta.get("source_doc_ids") or [])]
            if normalized_hint and (
                normalized_hint in cname
                or cname in normalized_hint
                or any(normalized_hint in s or s in normalized_hint for s in source_ids)
            ):
                return meta

        return None

    async def query_collection(
        self,
        collection_name: str,
        *,
        search_text: str | None = None,
        filters: dict[str, str] | None = None,
        sort_by: str | None = None,
        sort_order: str = "desc",
        limit: int = 15,
        include_draft: bool = False,
    ) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
        """Query rows from a CSV collection using accent/case-insensitive matching and optional tier/numeric sorting."""
        meta = await self.resolve_collection_metadata(collection_name)
        if meta is None:
            return None, []

        resolved_name = str(meta["collection_name"])
        if str(meta.get("status") or "active") == "draft" and not include_draft:
            return meta, []
        columns: list[str] = list(meta.get("columns") or [])
        bounded_limit = max(1, min(int(limit), 50))
        reverse = str(sort_order or "desc").strip().lower() != "asc"

        try:
            col = self._db[resolved_name]
            mongo_filter = self._build_mongo_filter(
                columns=columns,
                search_text=search_text,
                filters=filters,
                include_draft=include_draft,
                collection_name=resolved_name,
            )

            # Fetch full matching set when sorting (CSV collections are small, typically <200 rows)
            fetch_limit = 5000 if sort_by else bounded_limit
            if self._collection_supports_regex(col):
                cursor = col.find(mongo_filter)
                raw_docs = await cursor.to_list(length=fetch_limit)
            else:
                cursor = col.find({})
                all_docs = await cursor.to_list(length=5000)
                raw_docs = self._filter_rows_in_python(
                    all_docs,
                    columns=columns,
                    search_text=search_text,
                    filters=filters,
                    include_draft=include_draft,
                    collection_name=resolved_name,
                )[:fetch_limit]

            clean_rows = [{k: v for k, v in dict(doc).items() if k != "_id"} for doc in raw_docs]

            if sort_by and clean_rows:
                col_lookup = {_strip_accents(c.lower()): c for c in columns}
                sort_cols: list[str] = []
                for part in str(sort_by).split(","):
                    norm_part = _strip_accents(part.strip().lower())
                    if not norm_part:
                        continue
                    resolved_col = col_lookup.get(norm_part)
                    if resolved_col is None:
                        for alias in _SORT_COLUMN_ALIASES.get(norm_part, ()):
                            if alias in col_lookup:
                                resolved_col = col_lookup[alias]
                                break
                    if resolved_col and resolved_col not in sort_cols:
                        sort_cols.append(resolved_col)
                if sort_cols:
                    clean_rows.sort(
                        key=lambda r: tuple(_compute_cell_sort_key(r.get(c, "")) for c in sort_cols),
                        reverse=reverse,
                    )

            return meta, clean_rows[:bounded_limit]
        except PyMongoError as exc:
            logger.warning(f"Error de MongoDB al consultar colección CSV '{resolved_name}': {exc}")
            return meta, []

    async def aggregate_collection(
        self,
        collection_name: str,
        *,
        group_by_column: str | None = None,
        filters: dict[str, str] | None = None,
        include_distinct: bool = False,
        include_draft: bool = False,
    ) -> dict[str, Any]:
        """Compute exact total count, optional grouped breakdown, and distinct values.

        Supports both Motor MongoDB aggregation pipelines ($match + $group + $sort) and
        equivalent Python aggregation for lightweight Fake* test doubles.
        """
        meta = await self.resolve_collection_metadata(collection_name)
        if meta is None:
            return {
                "meta": None,
                "collection": collection_name,
                "total_count": 0,
                "group_by_column": None,
                "filters": {},
                "breakdown": {},
                "distinct_values": None,
                "rejected_columns": [],
            }

        resolved_name = str(meta["collection_name"])
        columns: list[str] = list(meta.get("columns") or [])
        col_lookup = {_strip_accents(c.lower()): c for c in columns}

        rejected_columns: list[str] = []
        allowed_filters: dict[str, str] = {}
        if filters:
            allowed_filters, filter_rejected = self.validate_filter_columns(columns, filters)
            rejected_columns.extend(filter_rejected)

        canonical_group_col: str | None = None
        if group_by_column is not None and str(group_by_column).strip():
            raw_group = str(group_by_column).strip()
            if raw_group.startswith("_") or raw_group.startswith("$"):
                rejected_columns.append(raw_group)
            else:
                matched_col = col_lookup.get(_strip_accents(raw_group.lower()))
                if matched_col is None:
                    rejected_columns.append(raw_group)
                else:
                    canonical_group_col = matched_col

        if rejected_columns:
            return {
                "meta": meta,
                "collection": resolved_name,
                "total_count": 0,
                "group_by_column": canonical_group_col,
                "filters": allowed_filters,
                "breakdown": {},
                "distinct_values": None,
                "rejected_columns": rejected_columns,
            }

        if str(meta.get("status") or "active") == "draft" and not include_draft:
            return {
                "meta": meta,
                "collection": resolved_name,
                "total_count": 0,
                "group_by_column": canonical_group_col,
                "filters": allowed_filters,
                "breakdown": {},
                "distinct_values": [] if (include_distinct and canonical_group_col) else None,
                "rejected_columns": [],
            }

        col = self._db[resolved_name]
        mongo_filter = self._build_mongo_filter(
            columns=columns,
            search_text=None,
            filters=allowed_filters or None,
            include_draft=include_draft,
            collection_name=resolved_name,
        )

        use_mongo_pipeline = self._collection_supports_regex(col) and hasattr(col, "aggregate")
        total_count = 0
        breakdown: dict[str, int] = {}
        distinct_values: list[str] | None = None

        if use_mongo_pipeline:
            if canonical_group_col is None:
                pipeline: list[dict[str, Any]] = []
                if mongo_filter:
                    pipeline.append({"$match": mongo_filter})
                pipeline.append({"$count": "total"})
                cursor = col.aggregate(pipeline)
                docs = await cursor.to_list(length=1)
                total_count = int(docs[0]["total"]) if docs else 0
            else:
                pipeline = []
                if mongo_filter:
                    pipeline.append({"$match": mongo_filter})
                pipeline.extend(
                    [
                        {
                            "$group": {
                                "_id": f"${canonical_group_col}",
                                "count": {"$sum": 1},
                            }
                        },
                        {"$sort": {"count": -1, "_id": 1}},
                    ]
                )
                cursor = col.aggregate(pipeline)
                docs = await cursor.to_list(length=5000)
                counts_list: list[tuple[str, int]] = []
                for doc in docs:
                    raw_key = doc.get("_id")
                    label = (
                        str(raw_key).strip()
                        if raw_key is not None and str(raw_key).strip()
                        else "(sin especificar)"
                    )
                    cnt = int(doc.get("count") or 0)
                    counts_list.append((label, cnt))
                    total_count += cnt
                counts_list.sort(key=lambda pair: (-pair[1], _strip_accents(pair[0].lower())))
                breakdown = {label: cnt for label, cnt in counts_list}
                if include_distinct:
                    distinct_values = sorted(
                        {
                            label
                            for label in breakdown
                            if label and label != "(sin especificar)"
                        },
                        key=lambda s: _strip_accents(s.lower()),
                    )
        else:
            cursor = col.find({})
            all_docs = await cursor.to_list(length=50000)
            matched = self._filter_rows_in_python(
                all_docs,
                columns=columns,
                search_text=None,
                filters=allowed_filters or None,
                include_draft=include_draft,
                collection_name=resolved_name,
            )
            total_count = len(matched)
            if canonical_group_col is not None:
                counts: dict[str, int] = {}
                distinct_map: dict[str, str] = {}
                for row in matched:
                    raw_val = row.get(canonical_group_col)
                    cleaned = str(raw_val).strip() if raw_val is not None else ""
                    label = cleaned if cleaned else "(sin especificar)"
                    counts[label] = counts.get(label, 0) + 1
                    if include_distinct and cleaned:
                        distinct_map.setdefault(_strip_accents(cleaned.lower()), cleaned)
                ordered_items = sorted(
                    counts.items(),
                    key=lambda pair: (-pair[1], _strip_accents(pair[0].lower())),
                )
                breakdown = {k: v for k, v in ordered_items}
                if include_distinct:
                    distinct_values = sorted(
                        distinct_map.values(),
                        key=lambda s: _strip_accents(s.lower()),
                    )

        return {
            "meta": meta,
            "collection": resolved_name,
            "total_count": total_count,
            "group_by_column": canonical_group_col,
            "filters": allowed_filters,
            "breakdown": breakdown,
            "distinct_values": distinct_values,
            "rejected_columns": [],
        }

    async def search_all_collections(
        self,
        *,
        search_text: str,
        limit_per_collection: int = 5,
        max_total: int = 15,
    ) -> list[tuple[dict[str, Any], list[dict[str, Any]]]]:
        """Search across all registered CSV collections for rows matching search_text."""
        if not search_text or not search_text.strip():
            return []
        collections = await self.list_collections()
        matches: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []
        total = 0
        for meta in collections:
            if total >= max_total:
                break
            remaining = min(limit_per_collection, max_total - total)
            _, rows = await self.query_collection(
                str(meta["collection_name"]),
                search_text=search_text,
                limit=remaining,
            )
            if rows:
                matches.append((meta, rows))
                total += len(rows)
        return matches

    @staticmethod
    def _collection_supports_regex(col: Any) -> bool:
        """Return False for lightweight in-memory test doubles that only support equality filters."""
        return not type(col).__name__.startswith("Fake")

    @staticmethod
    def validate_filter_columns(
        columns: list[str],
        filters: dict[str, str] | None,
    ) -> tuple[dict[str, str], list[str]]:
        """Strictly allowlist filter keys against collection columns; reject unknown or _/$-prefixed keys."""
        if not filters or not isinstance(filters, dict):
            return {}, []
        col_lookup = {_strip_accents(c.lower()): c for c in (columns or [])}
        allowed: dict[str, str] = {}
        rejected: list[str] = []
        for raw_col, raw_val in filters.items():
            key = str(raw_col or "").strip()
            if not key or key.startswith("_") or key.startswith("$"):
                rejected.append(key or "<empty>")
                continue
            target_col = col_lookup.get(_strip_accents(key.lower()))
            if target_col is None:
                rejected.append(key)
                continue
            if raw_val is None or not str(raw_val).strip():
                continue
            allowed[target_col] = str(raw_val).strip()
        return allowed, rejected

    @staticmethod
    def _resolve_filter_match_mode(
        target_col: str,
        collection_name: str | None = None,
    ) -> tuple[str, str | None]:
        """Resolve (mode, delimiter) for a filter column using CanonicalCatalogSchema when available."""
        if collection_name:
            schema = CANONICAL_CATALOG_SCHEMAS.get(collection_name)
            if schema is not None:
                return schema.match_mode(target_col)
        norm_col = _strip_accents(target_col.lower())
        if norm_col in _EXACT_BOUNDARY_FILTER_COLUMNS:
            return "exact", None
        return "free_text", None

    @staticmethod
    def _build_mongo_filter(
        *,
        columns: list[str],
        search_text: str | None,
        filters: dict[str, str] | None,
        include_draft: bool = False,
        collection_name: str | None = None,
    ) -> dict[str, Any]:
        clauses: list[dict[str, Any]] = []

        if not include_draft:
            clauses.append({"_status": {"$nin": list(NON_ACTIVE_STATUSES)}})

        allowed_filters, _ = CsvCatalogStore.validate_filter_columns(columns, filters)
        for target_col, val in allowed_filters.items():
            mode, delimiter = CsvCatalogStore._resolve_filter_match_mode(
                target_col, collection_name=collection_name
            )
            if mode == "multivalue_token" and delimiter:
                token_pattern = build_accent_insensitive_regex(val, token_delimiter=delimiter)
                exact_pattern = build_accent_insensitive_regex(val, exact=True)
                list_field = _MULTIVALUE_LIST_FIELD_MAP.get(_strip_accents(target_col.lower()))
                if list_field:
                    clauses.append(
                        {
                            "$or": [
                                {list_field: {"$regex": exact_pattern, "$options": "i"}},
                                {target_col: {"$regex": token_pattern, "$options": "i"}},
                            ]
                        }
                    )
                else:
                    clauses.append({target_col: {"$regex": token_pattern, "$options": "i"}})
            elif mode == "exact":
                pattern = build_accent_insensitive_regex(val, exact=True)
                clauses.append({target_col: {"$regex": pattern, "$options": "i"}})
            else:
                pattern = build_accent_insensitive_regex(val)
                clauses.append({target_col: {"$regex": pattern, "$options": "i"}})

        if search_text and search_text.strip():
            pattern = build_accent_insensitive_regex(search_text)
            if columns:
                clauses.append(
                    {"$or": [{col: {"$regex": pattern, "$options": "i"}} for col in columns]}
                )

        if not clauses:
            return {}
        if len(clauses) == 1:
            return clauses[0]
        return {"$and": clauses}

    @staticmethod
    def _filter_rows_in_python(
        rows: list[dict[str, Any]],
        *,
        columns: list[str],
        search_text: str | None,
        filters: dict[str, str] | None,
        include_draft: bool = False,
        collection_name: str | None = None,
    ) -> list[dict[str, Any]]:
        allowed_filters, _ = CsvCatalogStore.validate_filter_columns(columns, filters)
        compiled_filters: list[tuple[str, str, re.Pattern[str], str]] = []
        for target_col, val in allowed_filters.items():
            mode, delimiter = CsvCatalogStore._resolve_filter_match_mode(
                target_col, collection_name=collection_name
            )
            if mode == "multivalue_token" and delimiter:
                pat = re.compile(
                    build_accent_insensitive_regex(val, token_delimiter=delimiter),
                    re.IGNORECASE,
                )
            elif mode == "exact":
                pat = re.compile(build_accent_insensitive_regex(val, exact=True), re.IGNORECASE)
            else:
                pat = re.compile(build_accent_insensitive_regex(val), re.IGNORECASE)
            compiled_filters.append((target_col, mode, pat, val))

        search_re = (
            re.compile(build_accent_insensitive_regex(search_text), re.IGNORECASE)
            if search_text and search_text.strip()
            else None
        )

        matched: list[dict[str, Any]] = []
        for row in rows:
            if not include_draft and str(row.get("_status") or "active") in NON_ACTIVE_STATUSES:
                continue
            ok = True
            for target_col, mode, pat, raw_val in compiled_filters:
                if mode == "multivalue_token":
                    list_field = _MULTIVALUE_LIST_FIELD_MAP.get(_strip_accents(target_col.lower()))
                    list_val = row.get(list_field) if list_field else None
                    if isinstance(list_val, list):
                        norm_target = _strip_accents(raw_val.strip().lower())
                        if any(
                            _strip_accents(str(item).strip().lower()) == norm_target
                            for item in list_val
                        ):
                            continue
                    if not pat.search(str(row.get(target_col, ""))):
                        ok = False
                        break
                else:
                    val = str(row.get(target_col, "")).strip() if mode == "exact" else str(row.get(target_col, ""))
                    if not pat.search(val):
                        ok = False
                        break
            if not ok:
                continue
            if search_re is not None:
                fields_to_check = columns or [k for k in row.keys() if not k.startswith("_")]
                if not any(search_re.search(str(row.get(c, ""))) for c in fields_to_check):
                    continue
            matched.append(row)
        return matched

    def close(self) -> None:
        """Close owned AsyncIOMotorClient if created internally."""
        if self._owns_client and self._client is not None:
            try:
                self._client.close()
            except Exception:
                pass
            finally:
                self._client = None
