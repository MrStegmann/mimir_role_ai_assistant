"""Deterministic metadata inference and strict pre-indexing validation (User Story 2 - T012)."""

from __future__ import annotations

import re
import unicodedata
from typing import Mapping

from dmai_agent.rag.schemas import (
    VALID_CATEGORIAS,
    CategoriaDominio,
    ChunkPayload,
    TipoContenido,
)

# Exact document-level overrides for the 34 manual files
DOC_TIPO_MAP: dict[str, TipoContenido] = {
    "arcane_spells": "hechizo",
    "elemental_spells": "hechizo",
    "hechizos_de_elune": "hechizo",
    "grimorio_de_hechizos_de_elune": "hechizo",
    "hechizos_de_chi": "hechizo",
    "hechizos_vil": "hechizo",
    "holy_light_spells": "hechizo",
    "nature_spells": "hechizo",
    "shadow_spells": "hechizo",
    "hechizos_de_nigromancia": "hechizo",
    "lista_de_hechizos_de_nigromancia_csv": "hechizo",
    "gu_a_de_creaci_n_y_balance_de_hechizos_v1_0": "hechizo",
    "gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2": "regla",
    "spells": "hechizo",
    "skills": "habilidad",
    "runes": "regla",
    "magic_runes": "regla",
    "constitution_skills": "habilidad",
    "dex_skills": "habilidad",
    "strength_skills": "habilidad",
    "rasgos_negativos": "rasgo",
    "rasgos_positivos": "rasgo",
    "heroics_examples": "heroica",
    "gu_a_oficial_de_aptitudes_heroicas_v1_0": "heroica",
    "gu_a_de_armaduras_y_escudos_v1_0": "equipo",
    "gu_a_de_armas_y_munici_n_v1_0": "equipo",
    "guia_implementacion_trp3_extended_v1_0": "equipo",
    "guia_oficial_crear_ficha": "regla",
    "sistema_de_profesiones_v1_0": "profesion",
    "gu_a_oficial_para_usuarios_de_elune_v1_0": "clase",
    "gu_a_oficial_para_usuarios_de_la_luz_sagrada_v2_0": "clase",
    "gu_a_oficial_para_usuarios_de_la_naturaleza_versi_n_1_0": "clase",
    "gu_a_oficial_para_usuarios_de_lo_arcano_versi_n_1_0": "clase",
    "gu_a_oficial_para_usuarios_de_nigromancia_v1_0": "clase",
    "gu_a_oficial_para_usuarios_de_sombras_v1_0": "clase",
    "gu_a_para_usuarios_de_chi_v1_0": "clase",
    "gu_a_para_usuarios_elementalistas_v1_0": "clase",
    "gu_a_oficial_para_usuarios_de_magia_vil_v1_0": "clase",
    "gu_a_oficial_de_atributos_y_talentos_v1_0": "regla",
    "gu_a_oficial_de_caracter_sticas_especiales_de_raza_v1_0": "regla",
    "gu_a_oficial_de_combate_v1_0": "regla",
    "gu_a_oficial_de_estados_alterados_v1_0": "regla",
    "gu_a_oficial_de_heridas_y_sanaci_n_v1_0": "regla",
    "gu_a_oficial_de_mascotas_compa_eros_e_invocaciones_versi_n_1_0": "regla",
    "gu_a_oficial_de_progresi_n_y_niveles_versi_n_1_0": "regla",
    "gu_a_oficial_de_razas_y_linajes_v1_0": "regla",
    "gu_a_oficial_de_recursos_del_sistema_v1_0": "regla",
    "gu_a_oficial_de_reglas_del_sistema_versi_n_1_0": "regla",
}

DOC_CATEGORIA_MAP: dict[str, CategoriaDominio] = {
    "arcane_spells": "magia_arcana",
    "gu_a_oficial_para_usuarios_de_lo_arcano_versi_n_1_0": "magia_arcana",
    "gu_a_de_creaci_n_y_balance_de_hechizos_v1_0": "reglas_sistema",
    "gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2": "runas",
    "runes": "runas",
    "magic_runes": "runas",
    "spells": "general",
    "skills": "habilidades",
    "hechizos_de_elune": "elune",
    "grimorio_de_hechizos_de_elune": "elune",
    "gu_a_oficial_para_usuarios_de_elune_v1_0": "elune",
    "gu_a_oficial_para_usuarios_de_la_luz_sagrada_v2_0": "luz_sagrada",
    "holy_light_spells": "luz_sagrada",
    "gu_a_oficial_para_usuarios_de_la_naturaleza_versi_n_1_0": "naturaleza",
    "nature_spells": "naturaleza",
    "shadow_spells": "sombras",
    "gu_a_oficial_para_usuarios_de_sombras_v1_0": "sombras",
    "hechizos_de_nigromancia": "nigromancia",
    "lista_de_hechizos_de_nigromancia_csv": "nigromancia",
    "gu_a_oficial_para_usuarios_de_nigromancia_v1_0": "nigromancia",
    "hechizos_de_chi": "chi",
    "gu_a_para_usuarios_de_chi_v1_0": "chi",
    "elemental_spells": "elemental",
    "gu_a_para_usuarios_elementalistas_v1_0": "elemental",
    "hechizos_vil": "magia_vil",
    "gu_a_oficial_para_usuarios_de_magia_vil_v1_0": "magia_vil",
    "constitution_skills": "habilidades",
    "dex_skills": "habilidades",
    "strength_skills": "habilidades",
    "rasgos_negativos": "rasgos",
    "rasgos_positivos": "rasgos",
    "heroics_examples": "aptitudes_heroicas",
    "gu_a_oficial_de_aptitudes_heroicas_v1_0": "aptitudes_heroicas",
    "gu_a_de_armaduras_y_escudos_v1_0": "equipo",
    "gu_a_de_armas_y_munici_n_v1_0": "equipo",
    "guia_implementacion_trp3_extended_v1_0": "equipo",
    "guia_oficial_crear_ficha": "reglas_sistema",
    "sistema_de_profesiones_v1_0": "profesiones",
    "gu_a_oficial_de_combate_v1_0": "combate",
    "gu_a_oficial_de_estados_alterados_v1_0": "estados_heridas",
    "gu_a_oficial_de_heridas_y_sanaci_n_v1_0": "estados_heridas",
    "gu_a_oficial_de_mascotas_compa_eros_e_invocaciones_versi_n_1_0": "mascotas_invocaciones",
    "gu_a_oficial_de_progresi_n_y_niveles_versi_n_1_0": "progresion",
    "gu_a_oficial_de_razas_y_linajes_v1_0": "razas_linajes",
    "gu_a_oficial_de_caracter_sticas_especiales_de_raza_v1_0": "razas_linajes",
    "gu_a_oficial_de_atributos_y_talentos_v1_0": "atributos_talentos",
    "gu_a_oficial_de_recursos_del_sistema_v1_0": "reglas_sistema",
    "gu_a_oficial_de_reglas_del_sistema_versi_n_1_0": "reglas_sistema",
}

NIVEL_RANGO_RE = re.compile(
    r"\b(Truco|Rápido|Básico|Potente|Cataclismo|Nivel\s+\d+|Novato|Aprendiz|Artesano|Experto|Maestro|Gran\s+Maestro|Élite|Jefe|Mítico)\b",
    re.IGNORECASE,
)


def _strip_accents(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value)
    return "".join(ch for ch in normalized if not unicodedata.combining(ch)).lower()


def infer_tipo(doc_id: str, section_path: str = "", row: Mapping[str, str] | None = None) -> TipoContenido:
    """Deterministically infer TipoContenido from doc_id, section headings, or CSV columns."""
    if doc_id in DOC_TIPO_MAP:
        return DOC_TIPO_MAP[doc_id]

    probe = _strip_accents(f"{doc_id} {section_path}")
    if row:
        row_keys = {_strip_accents(k).replace(" ", "_") for k in row.keys() if k}
        if "rasgo" in row_keys:
            return "rasgo"
        if "tipo_de_hechizo" in row_keys or "tipo_hechizo" in row_keys or "ranuras_de_hechizo" in row_keys or "ranuras_hechizo" in row_keys:
            return "hechizo"
        if "personaje" in row_keys:
            return "heroica"
        if "coste_de_ranuras" in row_keys:
            return "habilidad"

    if any(k in probe for k in ("spell", "hechizo", "grimorio", "conjuro")):
        return "hechizo"
    if any(k in probe for k in ("skill", "habilidad")):
        return "habilidad"
    if "rasgo" in probe:
        return "rasgo"
    if any(k in probe for k in ("heroic", "heroica")):
        return "heroica"
    if any(k in probe for k in ("profesion", "oficio")):
        return "profesion"
    if any(k in probe for k in ("armadura", "escudo", "arma", "municion", "equipo")):
        return "equipo"
    if any(k in probe for k in ("usuarios_de", "usuarios_elementalistas", "clase")):
        return "clase"
    return "regla"


def _match_keyword_tokens(text: str, keywords: tuple[str, ...]) -> bool:
    """Match keywords on word/token boundaries (treating '_' as a boundary)."""
    normalized = re.sub(r"[_]+", " ", _strip_accents(text))
    for kw in keywords:
        kw_norm = re.sub(r"[_]+", " ", _strip_accents(kw)).strip()
        if not kw_norm:
            continue
        pattern = r"(?<![a-z0-9])" + re.escape(kw_norm) + r"(?![a-z0-9])"
        if re.search(pattern, normalized):
            return True
    return False


def infer_categoria(doc_id: str, section_path: str = "", row: Mapping[str, str] | None = None) -> CategoriaDominio:
    """Deterministically assign CategoriaDominio from controlled vocabulary with 'general' fallback."""
    if doc_id in DOC_CATEGORIA_MAP:
        return DOC_CATEGORIA_MAP[doc_id]

    primary_probe = _strip_accents(f"{doc_id} {section_path}")
    row_probe = ""
    if row:
        row_probe = _strip_accents(" ".join(str(v) for v in row.values() if v))

    keyword_rules: tuple[tuple[tuple[str, ...], CategoriaDominio], ...] = (
        (("magia vil", "magia_vil", "fuego vil", "vil", "fel", "brujo"), "magia_vil"),
        (("arcano", "arcana", "arcane", "kirin tor"), "magia_arcana"),
        (("luz_sagrada", "luz sagrada"), "luz_sagrada"),
        (("elune", "lunar", "estelar"), "elune"),
        (("nigromancia", "necrot", "necrotico", "necrotica", "plaga"), "nigromancia"),
        (("sombra", "sombras", "shadow", "vacio"), "sombras"),
        (("chi", "monje"), "chi"),
        (("elemental", "chaman"), "elemental"),
        (("naturaleza", "druida"), "naturaleza"),
        (("runa", "runas"), "runas"),
        (("heroic", "heroica", "heroicas"), "aptitudes_heroicas"),
        (("rasgo", "rasgos"), "rasgos"),
        (("profesion", "profesiones", "artesano"), "profesiones"),
        (("armadura", "escudo", "arma", "municion", "equipo"), "equipo"),
        (("skill", "skills", "habilidad", "habilidades"), "habilidades"),
        (("raza", "razas", "linaje", "linajes"), "razas_linajes"),
        (("atributo", "atributos", "talento", "talentos"), "atributos_talentos"),
        (("mascota", "mascotas", "invocacion", "invocaciones", "esbirro"), "mascotas_invocaciones"),
        (("herida", "heridas", "sanacion", "estado", "estados"), "estados_heridas"),
        (("progresion", "experiencia"), "progresion"),
        (("combate", "iniciativa", "defensa"), "combate"),
        (("recurso", "recursos", "sistema", "regla", "reglas"), "reglas_sistema"),
    )

    for keywords, cat in keyword_rules:
        if _match_keyword_tokens(primary_probe, keywords):
            return cat

    if row_probe:
        for keywords, cat in keyword_rules:
            if _match_keyword_tokens(row_probe, keywords):
                return cat

    return "general"


def infer_nivel_rango(
    *,
    section_path: str = "",
    text: str = "",
    row: Mapping[str, str] | None = None,
) -> str:
    """Infer nivel_rango from CSV row fields or Markdown heading/text with 'general' fallback."""
    if row:
        norm_row = {
            _strip_accents(k).replace(" ", "_"): v
            for k, v in row.items()
            if k
        }
        for col in ("tipo_de_hechizo", "tipo_hechizo", "niveles", "nivel", "rango", "tipo"):
            val = norm_row.get(col)
            if val and val.strip() and val.strip() != "-":
                return val.strip()

    for source in (section_path, text):
        if source:
            match = NIVEL_RANGO_RE.search(source)
            if match:
                return match.group(1).strip()

    return "general"


VERSION_RE = re.compile(r"(?:v|versi[oó_]?n[_ ]*)(\d+)[._](\d+)", re.IGNORECASE)


def infer_version(doc_id: str, filename: str = "") -> str:
    """Infer semantic version string (e.g. 'v2.0', 'v1.0') from filename or doc_id."""
    for candidate in (filename, doc_id):
        if not candidate:
            continue
        match = VERSION_RE.search(candidate)
        if match:
            return f"v{match.group(1)}.{match.group(2)}"
    return "v1.0"


def format_fuente(filename: str, section_or_row: str) -> str:
    """Build traceable source reference '{filename} :: {section_or_row}'."""
    clean_file = filename.strip()
    clean_ref = section_or_row.strip() or "General"
    return f"{clean_file} :: {clean_ref}"


def build_validated_payload(
    *,
    doc_id: str,
    tipo: TipoContenido,
    categoria: CategoriaDominio,
    nivel_rango: str,
    fuente: str,
    version: str = "v1.0",
    status: str = "oficial",
) -> ChunkPayload:
    """Construct and validate a ChunkPayload against the metadata contract."""
    resolved_categoria: CategoriaDominio = categoria if categoria in VALID_CATEGORIAS else "general"
    return ChunkPayload(
        doc_id=doc_id,
        tipo=tipo,
        categoria=resolved_categoria,
        nivel_rango=nivel_rango,
        fuente=fuente,
        version=version,
        status=status,  # type: ignore[arg-type]
    )
