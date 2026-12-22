"""Deterministic pre-ingestion validator for Markdown manuals in docs/manual/ (AC-01 to AC-09)."""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path
from typing import Any

import yaml

REQUIRED_FIELDS = (
    "doc_id",
    "version",
    "status",
    "effective_from",
    "lang",
    "domain",
    "source_type",
    "content_hash",
)
VALID_STATUSES = {"active", "deprecated", "draft"}
HTML_TAG_RE = re.compile(r"<\s*/?\s*(?:br|p|div|span|table|tr|td|th|b|i|em|strong|ul|ol|li|a)\b[^>]*>", re.IGNORECASE)
CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
MAX_SECTION_TOKENS = 800


def parse_frontmatter(raw_text: str) -> tuple[dict[str, Any] | None, str, str | None]:
    """Extract and parse leading YAML frontmatter block."""
    if not raw_text.startswith("---\n"):
        return None, raw_text, "Falta frontmatter YAML inicial ('---')."
    end_idx = raw_text.find("\n---\n", 4)
    if end_idx == -1:
        return None, raw_text, "Frontmatter YAML sin cierre ('---')."
    fm_block = raw_text[4:end_idx]
    body = raw_text[end_idx + 5 :].lstrip("\n")
    try:
        parsed = yaml.safe_load(fm_block)
    except yaml.YAMLError as exc:
        return None, body, f"Error de sintaxis YAML en frontmatter: {exc}"
    if not isinstance(parsed, dict):
        return None, body, "El frontmatter YAML debe ser un diccionario clave-valor."
    return parsed, body, None


def estimate_tokens(text: str) -> int:
    """Rough token estimate matching audit heuristic (~chars / 4.9)."""
    return max(0, int(round(len(text) / 4.9)))


def validate_file(path: Path) -> tuple[list[str], dict[str, Any] | None]:
    """Validate a single Markdown manual against AC structural and metadata rules."""
    errors: list[str] = []
    raw_bytes = path.read_bytes()

    if raw_bytes.startswith(b"\xef\xbb\xbf"):
        errors.append("Contiene BOM UTF-8.")
    if b"\r" in raw_bytes:
        errors.append("Contiene finales de línea CRLF/CR (debe ser LF).")

    try:
        raw_text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        return [f"Error de decodificación UTF-8: {exc}"], None

    if CONTROL_CHAR_RE.search(raw_text):
        errors.append("Contiene caracteres de control no permitidos.")

    fm, body, fm_err = parse_frontmatter(raw_text)
    if fm_err or fm is None:
        errors.append(fm_err or "Frontmatter inválido.")
        return errors, None

    for field in REQUIRED_FIELDS:
        val = fm.get(field)
        if val is None or (isinstance(val, str) and not val.strip()):
            errors.append(f"Campo obligatorio ausente o vacío en frontmatter: '{field}'.")

    status = fm.get("status")
    if status not in VALID_STATUSES:
        errors.append(f"Valor inválido para 'status': {status!r} (permitidos: {sorted(VALID_STATUSES)}).")

    expected_hash = f"sha256:{hashlib.sha256(body.encode('utf-8')).hexdigest()}"
    if fm.get("content_hash") != expected_hash:
        errors.append(
            f"content_hash no coincide (frontmatter={fm.get('content_hash')}, calculado={expected_hash})."
        )

    # Structural Markdown checks
    lines = body.split("\n")
    in_fence = False
    h1_count = 0
    prev_level = 0
    sections: list[tuple[str, int, list[str]]] = []
    cur_title = "(preambulo)"
    cur_start = 1
    cur_lines: list[str] = []

    for lineno, line in enumerate(lines, start=1):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            cur_lines.append(line)
            continue
        if in_fence:
            cur_lines.append(line)
            continue

        if HTML_TAG_RE.search(line):
            errors.append(f"HTML residual detectado en línea {lineno}: {line.strip()[:80]}")

        m = HEADING_RE.match(line)
        if m:
            if cur_lines:
                sections.append((cur_title, cur_start, cur_lines))
            level = len(m.group(1))
            title = m.group(2)
            if level == 1:
                h1_count += 1
            if prev_level and level > prev_level + 1:
                errors.append(
                    f"Salto de jerarquía de encabezado (H{prev_level} -> H{level}) en línea {lineno}: '{title}'."
                )
            prev_level = level
            cur_title = title
            cur_start = lineno
            cur_lines = []
        else:
            cur_lines.append(line)

    if cur_lines:
        sections.append((cur_title, cur_start, cur_lines))

    if in_fence:
        errors.append("Bloque de código fenced (```) sin cerrar.")

    if h1_count != 1:
        errors.append(f"Se esperaba exactamente 1 encabezado H1, encontrados: {h1_count}.")

    for title, start_line, sec_lines in sections:
        text = "\n".join(sec_lines).strip()
        toks = estimate_tokens(text)
        if toks > MAX_SECTION_TOKENS:
            errors.append(
                f"Sección '{title}' (L{start_line}) supera {MAX_SECTION_TOKENS} tokens estimados (~{toks})."
            )

    return errors, fm


def validate_directory(manual_dir: Path) -> int:
    """Validate all .md manuals in manual_dir and check cross-document uniqueness."""
    if not manual_dir.exists() or not manual_dir.is_dir():
        print(f"ERROR: Directorio no encontrado: {manual_dir}", file=sys.stderr)
        return 2

    md_files = sorted(manual_dir.glob("*.md"))
    if not md_files:
        print(f"ERROR: No se encontraron archivos .md en {manual_dir}", file=sys.stderr)
        return 2

    total_errors = 0
    seen_active_doc_ids: dict[str, Path] = {}
    seen_hashes: dict[str, Path] = {}

    for path in md_files:
        errs, fm = validate_file(path)
        if fm:
            doc_id = str(fm.get("doc_id", ""))
            status = fm.get("status")
            c_hash = str(fm.get("content_hash", ""))
            if status == "active" and doc_id:
                if doc_id in seen_active_doc_ids:
                    errs.append(
                        f"doc_id activo duplicado '{doc_id}' (también en {seen_active_doc_ids[doc_id].name})."
                    )
                else:
                    seen_active_doc_ids[doc_id] = path
            if c_hash:
                if c_hash in seen_hashes:
                    errs.append(
                        f"Colisión de content_hash con {seen_hashes[c_hash].name}."
                    )
                else:
                    seen_hashes[c_hash] = path

        if errs:
            total_errors += len(errs)
            print(f"[FAIL] {path.name}")
            for err in errs:
                print(f"  - {err}")
        else:
            print(f"[OK]   {path.name}")

    print(f"\nResumen: {len(md_files)} manuales revisados, {total_errors} errores.")
    return 0 if total_errors == 0 else 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Validador pre-ingesta AC para manuales Markdown.")
    parser.add_argument(
        "--manual-dir",
        type=Path,
        default=Path("docs/manual"),
        help="Ruta al directorio de manuales Markdown (por defecto: docs/manual).",
    )
    args = parser.parse_args()
    raise SystemExit(validate_directory(args.manual_dir))


if __name__ == "__main__":
    main()
