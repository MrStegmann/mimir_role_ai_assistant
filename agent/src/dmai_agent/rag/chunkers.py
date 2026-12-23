"""Structural chunkers for Markdown (markdown-it-py) and CSV (csv.DictReader) manual files."""

from __future__ import annotations

import csv
import io
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from markdown_it import MarkdownIt

from dmai_agent.rag.metadata import (
    build_validated_payload,
    format_fuente,
    infer_categoria,
    infer_nivel_rango,
    infer_tipo,
    infer_version,
)
from dmai_agent.rag.schemas import ChunkPayload, ChunkUnit, build_chunk_id

NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")

SEMANTIC_HEADER_PREFIX = "[Fuente:"


def format_semantic_chunk_header(payload: ChunkPayload) -> str:
    """Build a semantic and lexical metadata header line for BAAI/bge-m3 dense + sparse indexing."""
    categoria_natural = payload.categoria.replace("_", " ")
    if categoria_natural != payload.categoria:
        categoria_label = f"{payload.categoria} ({categoria_natural})"
    else:
        categoria_label = payload.categoria

    return (
        f"[Fuente: {payload.fuente} | Tipo: {payload.tipo} | "
        f"Categoría: {categoria_label} | Nivel/Rango: {payload.nivel_rango}]"
    )


def enrich_chunk_text(body_text: str, payload: ChunkPayload) -> str:
    """Prepend the semantic metadata header to body_text idempotently."""
    cleaned = body_text.strip()
    if cleaned.startswith(SEMANTIC_HEADER_PREFIX):
        return cleaned
    header = format_semantic_chunk_header(payload)
    return f"{header}\n{cleaned}"


def normalize_doc_id(filename: str) -> str:
    """Derive normalized ASCII lowercase doc_id ([a-z0-9_]+) from filename stem."""
    stem = Path(filename.strip()).stem
    normalized = unicodedata.normalize("NFKD", stem)
    ascii_only = "".join(ch for ch in normalized if not unicodedata.combining(ch)).lower()
    slug = NON_ALNUM_RE.sub("_", ascii_only).strip("_")
    if not slug:
        raise ValueError(f"No se pudo derivar un doc_id válido desde '{filename}'.")
    return slug


def _looks_like_csv_content(raw_text: str) -> bool:
    """Detect files (such as lista_de_hechizos_de_nigromancia_csv.md) that store CSV tables."""
    first_non_empty = next((line.strip() for line in raw_text.splitlines() if line.strip()), "")
    if not first_non_empty or first_non_empty.startswith("#"):
        return False
    comma_count = first_non_empty.count(",")
    if comma_count < 3:
        return False
    try:
        reader = csv.reader(io.StringIO(raw_text))
        header = next(reader, [])
        second = next(reader, [])
        return len(header) >= 4 and len(second) == len(header)
    except csv.Error:
        return False


def _format_csv_rows_to_chunks(
    raw_text: str,
    *,
    doc_id: str,
    filename: str,
) -> list[ChunkUnit]:
    """Parse CSV text with csv.DictReader and convert each valid row into a validated ChunkUnit."""
    reader = csv.DictReader(io.StringIO(raw_text))
    chunks: list[ChunkUnit] = []
    chunk_index = 0

    for row_number, raw_row in enumerate(reader, start=2):
        if not raw_row:
            continue

        cleaned_row: dict[str, str] = {}
        for k, v in raw_row.items():
            if k is None:
                continue
            key_clean = k.strip()
            if not key_clean:
                continue
            val_clean = (v or "").strip()
            cleaned_row[key_clean] = val_clean

        # Skip completely empty rows
        if not cleaned_row or all(val == "" for val in cleaned_row.values()):
            continue

        norm_row_lookup = {k.strip().lower(): v for k, v in cleaned_row.items()}
        primary_label = (
            norm_row_lookup.get("nombre")
            or norm_row_lookup.get("rasgo")
            or norm_row_lookup.get("personaje")
            or next((v for v in cleaned_row.values() if v), f"Fila {row_number}")
        )

        kv_lines = [f"Documento: {filename} ({doc_id}) | Entrada: {primary_label}"]
        for key, value in cleaned_row.items():
            display_val = value if value != "" else "-"
            kv_lines.append(f"{key}: {display_val}")

        raw_body = "\n".join(kv_lines)
        section_ref = f"Fila {row_number} ({primary_label})"

        tipo = infer_tipo(doc_id, section_path=primary_label, row=cleaned_row)
        categoria = infer_categoria(doc_id, section_path=primary_label, row=cleaned_row)
        nivel_rango = infer_nivel_rango(section_path=primary_label, text=raw_body, row=cleaned_row)
        fuente = format_fuente(filename, section_ref)
        payload = build_validated_payload(
            doc_id=doc_id,
            tipo=tipo,
            categoria=categoria,
            nivel_rango=nivel_rango,
            fuente=fuente,
            version=infer_version(doc_id, filename),
        )
        enriched_text = enrich_chunk_text(raw_body, payload)

        chunks.append(
            ChunkUnit(
                chunk_id=build_chunk_id(doc_id, chunk_index),
                chunk_index=chunk_index,
                text=enriched_text,
                payload=payload,
            )
        )
        chunk_index += 1

    return chunks


def chunk_csv_file(file_path: Path) -> list[ChunkUnit]:
    """Convert each valid UTF-8 CSV row into a self-contained key-value ChunkUnit."""
    raw_text = file_path.read_text(encoding="utf-8-sig")
    doc_id = normalize_doc_id(file_path.name)
    return _format_csv_rows_to_chunks(raw_text, doc_id=doc_id, filename=file_path.name)


@dataclass
class _MarkdownBlock:
    """A top-level structural block inside a heading section."""

    kind: str  # "table" | "fence" | "prose"
    text: str

    @property
    def is_protected(self) -> bool:
        return self.kind in ("table", "fence")


@dataclass
class _MarkdownSection:
    """A Markdown section associated with a full heading hierarchy path."""

    heading_path: list[str]
    heading_levels: list[int] = field(default_factory=list)
    blocks: list[_MarkdownBlock] = field(default_factory=list)

    @property
    def h2_parent_key(self) -> tuple[str, ...] | None:
        """Return the heading path up to the active level-2 (##) heading, if any."""
        for idx, lvl in enumerate(self.heading_levels):
            if lvl == 2:
                return tuple(self.heading_path[: idx + 1])
        return None


def _extract_markdown_sections(raw_text: str, fallback_title: str) -> list[_MarkdownSection]:
    """Parse Markdown AST via markdown-it-py (with GFM table enabled) into heading sections."""
    md = MarkdownIt("commonmark").enable("table")
    tokens = md.parse(raw_text)
    lines = raw_text.splitlines()

    heading_stack: list[tuple[int, str]] = []
    sections: list[_MarkdownSection] = []
    current_section = _MarkdownSection(heading_path=[fallback_title])

    idx = 0
    total = len(tokens)
    while idx < total:
        token = tokens[idx]

        if token.type == "heading_open":
            level = int(token.tag[1]) if token.tag.startswith("h") and token.tag[1:].isdigit() else 1
            inline_tok = tokens[idx + 1] if (idx + 1) < total else None
            heading_text = (inline_tok.content if inline_tok else "").strip()
            # Clean markdown formatting markers in heading title for readable context path
            heading_clean = re.sub(r"[*_`~]+", "", heading_text).strip() or fallback_title

            if current_section.blocks:
                sections.append(current_section)

            while heading_stack and heading_stack[-1][0] >= level:
                heading_stack.pop()
            heading_stack.append((level, heading_clean))

            current_section = _MarkdownSection(
                heading_path=[title for _, title in heading_stack],
                heading_levels=[lvl for lvl, _ in heading_stack],
            )
            idx += 3  # heading_open, inline, heading_close
            continue

        if token.type == "hr":
            idx += 1
            continue

        if token.level == 0 and token.map:
            start_line, end_line = token.map
            block_text = "\n".join(lines[start_line:end_line]).strip()
            if block_text:
                if token.type == "table_open":
                    kind = "table"
                elif token.type in ("fence", "code_block"):
                    kind = "fence"
                else:
                    kind = "prose"
                current_section.blocks.append(_MarkdownBlock(kind=kind, text=block_text))

            # Advance past any nested tokens belonging to this top-level block
            if token.nesting == 1:
                close_type = token.type.replace("_open", "_close")
                depth = 1
                idx += 1
                while idx < total and depth > 0:
                    if tokens[idx].type == token.type:
                        depth += 1
                    elif tokens[idx].type == close_type:
                        depth -= 1
                    idx += 1
                continue

        idx += 1

    if current_section.blocks:
        sections.append(current_section)

    return sections


def _split_markdown_table(table_text: str, prefix_len: int, max_chars: int) -> list[str]:
    """Split an oversized GFM table by row groups, repeating the header and separator row in each sub-table."""
    raw_lines = [line.rstrip() for line in table_text.splitlines() if line.strip()]
    if len(raw_lines) < 3:
        return [table_text]

    header_row = raw_lines[0]
    sep_row = raw_lines[1]
    if not (header_row.lstrip().startswith("|") and sep_row.lstrip().startswith("|") and "-" in sep_row):
        return [table_text]

    table_header = f"{header_row}\n{sep_row}"
    base_overhead = prefix_len + len(table_header)
    data_rows = raw_lines[2:]

    sub_tables: list[str] = []
    current_rows: list[str] = []
    current_len = base_overhead

    for row in data_rows:
        row_addition = 1 + len(row)  # "\n" + row
        if current_rows and (current_len + row_addition) > max_chars:
            sub_tables.append(table_header + "\n" + "\n".join(current_rows))
            current_rows = [row]
            current_len = base_overhead + row_addition
        else:
            current_rows.append(row)
            current_len += row_addition

    if current_rows:
        sub_tables.append(table_header + "\n" + "\n".join(current_rows))

    return sub_tables or [table_text]


def _split_oversized_prose(prose_text: str, prefix_len: int, max_chars: int) -> list[str]:
    """Split an oversized prose or bullet-list block on line boundaries (keeping indented sub-bullets with parents)."""
    lines = prose_text.splitlines()
    if len(lines) <= 1:
        return [prose_text]

    # Group top-level items with any immediately following indented continuation/sub-bullet lines
    items: list[str] = []
    for line in lines:
        if items and (line.startswith("  ") or line.startswith("\t")):
            items[-1] = f"{items[-1]}\n{line}"
        else:
            items.append(line)

    parts: list[str] = []
    current_items: list[str] = []
    current_len = prefix_len

    for item in items:
        addition = len(item) + (1 if current_items else 0)
        if current_items and (current_len + addition) > max_chars:
            parts.append("\n".join(current_items))
            current_items = [item]
            current_len = prefix_len + len(item)
        else:
            current_items.append(item)
            current_len += addition

    if current_items:
        parts.append("\n".join(current_items))

    return parts or [prose_text]


def _split_section_blocks(
    section: _MarkdownSection,
    max_chars: int,
) -> list[str]:
    """Assemble section blocks into chunk texts <= max_chars, splitting oversized tables and prose/list blocks."""
    header_prefix = " > ".join(section.heading_path)
    prefix_line = f"[{header_prefix}]"

    full_body = "\n\n".join(b.text for b in section.blocks).strip()
    if not full_body:
        return []

    full_text = f"{prefix_line}\n\n{full_body}"
    if len(full_text) <= max_chars:
        return [full_text]

    prefix_overhead = len(prefix_line) + 2

    # Expand oversized tables into header-preserving row groups and oversized prose/lists on line boundaries; keep fences atomic.
    units: list[str] = []
    for block in section.blocks:
        text = block.text.strip()
        if not text:
            continue
        if block.kind == "table" and (prefix_overhead + len(text)) > max_chars:
            units.extend(_split_markdown_table(text, prefix_len=prefix_overhead, max_chars=max_chars))
        elif block.kind == "prose" and (prefix_overhead + len(text)) > max_chars:
            units.extend(_split_oversized_prose(text, prefix_len=prefix_overhead, max_chars=max_chars))
        else:
            units.append(text)

    # Group units on block boundaries repeating the parent heading path
    sub_texts: list[str] = []
    current_parts: list[str] = []
    current_len = prefix_overhead

    for unit in units:
        addition = len(unit) + (2 if current_parts else 0)
        if current_parts and (current_len + addition) > max_chars:
            sub_texts.append(f"{prefix_line}\n\n" + "\n\n".join(current_parts))
            current_parts = [unit]
            current_len = prefix_overhead + len(unit)
        else:
            current_parts.append(unit)
            current_len += addition

    if current_parts:
        sub_texts.append(f"{prefix_line}\n\n" + "\n\n".join(current_parts))

    return sub_texts


def _coalesce_h2_subsections(
    sections: list[_MarkdownSection],
    max_chars: int,
) -> list[_MarkdownSection]:
    """Merge consecutive small ###/#### subsections under the same ## parent when they fit max_chars."""
    if not sections:
        return sections

    coalesced: list[_MarkdownSection] = []
    idx = 0
    total = len(sections)

    while idx < total:
        base = sections[idx]
        parent_key = base.h2_parent_key
        if parent_key is None:
            coalesced.append(base)
            idx += 1
            continue

        # Start a merged group anchored at the ## parent heading path
        parent_len = len(parent_key)
        group_path = list(parent_key)
        group_levels = list(base.heading_levels[:parent_len])
        group_blocks: list[_MarkdownBlock] = []

        def _append_section_blocks(sec: _MarkdownSection, target: list[_MarkdownBlock]) -> None:
            if len(sec.heading_path) > parent_len:
                sub_title = " > ".join(sec.heading_path[parent_len:])
                sub_lvl = sec.heading_levels[-1] if sec.heading_levels else 3
                hashes = "#" * min(max(sub_lvl, 3), 6)
                target.append(_MarkdownBlock(kind="prose", text=f"{hashes} {sub_title}"))
            target.extend(sec.blocks)

        _append_section_blocks(base, group_blocks)
        prefix_line = f"[{' > '.join(group_path)}]"

        j = idx + 1
        while j < total and sections[j].h2_parent_key == parent_key:
            candidate_blocks = list(group_blocks)
            _append_section_blocks(sections[j], candidate_blocks)
            candidate_body = "\n\n".join(b.text for b in candidate_blocks).strip()
            candidate_text = f"{prefix_line}\n\n{candidate_body}"
            if len(candidate_text) <= max_chars:
                group_blocks = candidate_blocks
                j += 1
            else:
                break

        if j == idx + 1:
            # No following subsections were merged; keep original section untouched (preserves exact heading_path)
            coalesced.append(base)
        else:
            coalesced.append(
                _MarkdownSection(
                    heading_path=group_path,
                    heading_levels=group_levels,
                    blocks=group_blocks,
                )
            )
        idx = j

    return coalesced


def _strip_yaml_frontmatter(raw_text: str) -> str:
    """Strip leading YAML frontmatter block (--- ... ---) so it is not parsed as Markdown content."""
    normalized = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    if normalized.startswith("---\n"):
        end_idx = normalized.find("\n---\n", 4)
        if end_idx != -1:
            return normalized[end_idx + 5 :].lstrip("\n")
    return normalized


def chunk_markdown_file(file_path: Path, max_chars: int = 1800) -> list[ChunkUnit]:
    """Split a Markdown manual file by heading hierarchy while keeping tables and stat blocks intact."""
    raw_text = _strip_yaml_frontmatter(file_path.read_text(encoding="utf-8-sig"))
    doc_id = normalize_doc_id(file_path.name)

    # Handle .md files in docs/manual/ that actually store raw CSV data
    if _looks_like_csv_content(raw_text):
        return _format_csv_rows_to_chunks(raw_text, doc_id=doc_id, filename=file_path.name)

    sections = _coalesce_h2_subsections(
        _extract_markdown_sections(raw_text, fallback_title=doc_id),
        max_chars=max_chars,
    )
    chunks: list[ChunkUnit] = []
    chunk_index = 0

    for section in sections:
        section_path_str = " > ".join(section.heading_path)
        chunk_texts = _split_section_blocks(section, max_chars=max_chars)
        total_parts = len(chunk_texts)

        for part_idx, text in enumerate(chunk_texts, start=1):
            section_ref = (
                section_path_str
                if total_parts == 1
                else f"{section_path_str} (Parte {part_idx}/{total_parts})"
            )
            tipo = infer_tipo(doc_id, section_path=section_path_str)
            categoria = infer_categoria(doc_id, section_path=section_path_str)
            nivel_rango = infer_nivel_rango(section_path=section_path_str, text=text)
            fuente = format_fuente(file_path.name, section_ref)
            payload = build_validated_payload(
                doc_id=doc_id,
                tipo=tipo,
                categoria=categoria,
                nivel_rango=nivel_rango,
                fuente=fuente,
                version=infer_version(doc_id, file_path.name),
            )
            enriched_text = enrich_chunk_text(text, payload)

            chunks.append(
                ChunkUnit(
                    chunk_id=build_chunk_id(doc_id, chunk_index),
                    chunk_index=chunk_index,
                    text=enriched_text,
                    payload=payload,
                )
            )
            chunk_index += 1

    return chunks


def chunk_text_file(file_path: Path, max_chars: int = 1800) -> list[ChunkUnit]:
    """Split a plain-text (.txt) manual file by headings or paragraph boundaries into validated ChunkUnits."""
    raw_text = file_path.read_text(encoding="utf-8-sig")
    doc_id = normalize_doc_id(file_path.name)

    if _looks_like_csv_content(raw_text):
        return _format_csv_rows_to_chunks(raw_text, doc_id=doc_id, filename=file_path.name)

    # If the .txt file uses Markdown-style headings, reuse structural Markdown chunking
    if any(line.lstrip().startswith("#") for line in raw_text.splitlines()):
        return chunk_markdown_file(file_path, max_chars=max_chars)

    paragraphs = [p.strip() for p in re.split(r"\r?\n\s*\r?\n", raw_text) if p.strip()]
    if not paragraphs:
        return []

    grouped_texts: list[str] = []
    current_parts: list[str] = []
    current_len = 0
    for para in paragraphs:
        addition = len(para) + (2 if current_parts else 0)
        if current_parts and (current_len + addition) > max_chars:
            grouped_texts.append("\n\n".join(current_parts))
            current_parts = [para]
            current_len = len(para)
        else:
            current_parts.append(para)
            current_len += addition
    if current_parts:
        grouped_texts.append("\n\n".join(current_parts))

    chunks: list[ChunkUnit] = []
    total_parts = len(grouped_texts)
    tipo = infer_tipo(doc_id, section_path=doc_id)
    categoria = infer_categoria(doc_id, section_path=doc_id)

    for chunk_index, text in enumerate(grouped_texts):
        section_ref = doc_id if total_parts == 1 else f"{doc_id} (Parte {chunk_index + 1}/{total_parts})"
        nivel_rango = infer_nivel_rango(section_path=doc_id, text=text)
        fuente = format_fuente(file_path.name, section_ref)
        payload = build_validated_payload(
            doc_id=doc_id,
            tipo=tipo,
            categoria=categoria,
            nivel_rango=nivel_rango,
            fuente=fuente,
            version=infer_version(doc_id, file_path.name),
        )
        enriched_text = enrich_chunk_text(text, payload)
        chunks.append(
            ChunkUnit(
                chunk_id=build_chunk_id(doc_id, chunk_index),
                chunk_index=chunk_index,
                text=enriched_text,
                payload=payload,
            )
        )

    return chunks


def chunk_manual_directory(manual_dir: Path, max_chars: int = 1800) -> dict[str, list[ChunkUnit]]:
    """Process all .md and .txt files in manual_dir for Qdrant (ignoring .csv files stored in MongoDB)."""
    if not manual_dir.exists() or not manual_dir.is_dir():
        raise FileNotFoundError(f"El directorio del manual no existe: {manual_dir}")

    grouped: dict[str, list[ChunkUnit]] = {}
    files = sorted(
        [p for p in manual_dir.iterdir() if p.is_file() and p.suffix.lower() in (".md", ".txt")],
        key=lambda p: p.name.lower(),
    )

    for file_path in files:
        doc_id = normalize_doc_id(file_path.name)
        ext = file_path.suffix.lower()
        if ext == ".txt":
            grouped[doc_id] = chunk_text_file(file_path, max_chars=max_chars)
        else:
            grouped[doc_id] = chunk_markdown_file(file_path, max_chars=max_chars)

    return grouped
