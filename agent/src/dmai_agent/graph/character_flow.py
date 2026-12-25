"""Non-linear character sheet update extraction, sheet summary rendering, and reset confirmation flow."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone

from dmai_agent.persistence.schemas import (
    CHARACTER_NODE_ORDER,
    CharacterSheet,
    compute_next_suggested_step,
)


def _norm(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.lower().strip())
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


RESET_REQUEST_RE = re.compile(
    r"\b(nuevo personaje|nueva ficha|reiniciar personaje|reiniciar ficha|empezar de cero|borrar ficha|resetear ficha)\b"
)
RESET_CONFIRM_RE = re.compile(
    r"\b(confirmo|confirmar|si,?\s*reiniciar|si,?\s*crear nuevo|si,?\s*nuevo personaje|adelante con el reinicio|de acuerdo,?\s*reinicia)\b"
)
RESET_CANCEL_RE = re.compile(
    r"\b(cancelar|no reiniciar|mantener mi ficha|conservar ficha|no,?\s*gracias)\b"
)
VIEW_ONLY_SHEET_RE = re.compile(
    r"^(ver|mostrar|muestrame|consultar|revisar|estado de)\s+(mi\s+)?(ficha|personaje)(\s+actual)?[!¡?. ]*$"
)

# Official manual caps for character creation (FR-007)
MIN_ATTRIBUTE_VALUE = 0
MAX_ATTRIBUTE_VALUE = 6
MAX_TALENTS_COUNT = 10

# Field extraction patterns supporting natural Spanish or explicit key: value syntax
NAME_RE = re.compile(
    r"(?:nombre(?:\s+del\s+personaje)?\s*[:=]\s*|llamarlo\s+|se\s+llama\s+|mi\s+nombre\s+es\s+)([A-Za-zÁÉÍÓÚáéíóúÑñ0-9' -]{2,40})",
    re.IGNORECASE,
)
RAZA_RE = re.compile(
    r"(?:raza(?:\s*/\s*linaje|\s+o\s+linaje)?|linaje)\s*(?:[:=]|es|sera)?\s*([A-Za-zÁÉÍÓÚáéíóúÑñ -]{3,40}?)(?=[,.;]|\s+(?:con|(?:y\s+)?(?:profesion|atributos|talentos|rasgos|hechizos|aptitudes))|$)",
    re.IGNORECASE,
)
PROFESION_RE = re.compile(
    r"(?:profesion)\s*(?:[:=]|es|sera)?\s*([A-Za-zÁÉÍÓÚáéíóúÑñ -]{3,40}?)(?=[,.;]|\s+(?:con|(?:y\s+)?(?:raza|linaje|atributos|talentos|rasgos|hechizos|aptitudes))|$)",
    re.IGNORECASE,
)
# Official 7 manual attributes: Fuerza, Destreza, Constitución, Inteligencia, Voluntad, Sabiduría, Carisma
ATRIBUTO_PAIR_RE = re.compile(
    r"\b(Fuerza|Destreza|Constituci[oó]n|Inteligencia|Voluntad|Sabidur[ií]a|Carisma)\s*[:=]?\s*(\d{1,2})\b",
    re.IGNORECASE,
)
_FIELD_HEADER_STOP = (
    r"(?=[.;\n]|\s+(?:y\s+|e\s+)?(?:nombre|raza|linaje|profesion|atributos?|talentos?|rasgos?\s+positivos?|rasgos?\s+negativos?|hechizos?|aptitudes?\s+heroicas?)\s*[:=]|$)"
)

TALENTOS_RE = re.compile(
    rf"(?:talentos?)\s*[:=]\s*(.+?){_FIELD_HEADER_STOP}",
    re.IGNORECASE,
)
RASGOS_POS_RE = re.compile(
    rf"(?:rasgos?\s+positivos?)\s*[:=]\s*(.+?){_FIELD_HEADER_STOP}",
    re.IGNORECASE,
)
RASGOS_NEG_RE = re.compile(
    rf"(?:rasgos?\s+negativos?)\s*[:=]\s*(.+?){_FIELD_HEADER_STOP}",
    re.IGNORECASE,
)
HECHIZOS_RE = re.compile(
    rf"(?:hechizos?)\s*[:=]\s*(.+?){_FIELD_HEADER_STOP}",
    re.IGNORECASE,
)
APTITUDES_RE = re.compile(
    rf"(?:aptitudes?\s+heroicas?)\s*[:=]\s*(.+?){_FIELD_HEADER_STOP}",
    re.IGNORECASE,
)


def _split_list_items(raw: str) -> list[str]:
    items = [part.strip(" -•\t") for part in re.split(r"[,/]|(?:\s+y\s+)", raw) if part.strip(" -•\t")]
    return [it for it in items if it]


@dataclass
class CharacterTurnResolution:
    """Outcome of analyzing a player's character creation turn."""

    sheet: CharacterSheet
    pending_reset_confirmation: bool = False
    requires_reset_Archive: bool = False
    is_pure_sheet_action: bool = False
    applied_changes: list[str] = field(default_factory=list)
    direct_response: str | None = None
    consultation_notes: list[str] = field(default_factory=list)
    current_node: str = "raza_linaje"


def get_active_character_node(sheet: CharacterSheet | None) -> str:
    """Return the first incomplete node in CHARACTER_NODE_ORDER for guided node-based creation."""
    if sheet is None or not sheet.raza_linaje:
        return CHARACTER_NODE_ORDER[0]
    if not sheet.atributos:
        return CHARACTER_NODE_ORDER[1]
    if not sheet.talentos:
        return CHARACTER_NODE_ORDER[2]
    if not sheet.rasgos_positivos:
        return CHARACTER_NODE_ORDER[3]
    if not sheet.rasgos_negativos:
        return CHARACTER_NODE_ORDER[4]
    if not sheet.profesion:
        return CHARACTER_NODE_ORDER[5]
    if not sheet.hechizos:
        return CHARACTER_NODE_ORDER[6]
    if not sheet.aptitudes_heroicas:
        return CHARACTER_NODE_ORDER[7]
    return CHARACTER_NODE_ORDER[8]


def advance_character_node(sheet: CharacterSheet | None) -> tuple[str, str]:
    """Return (active_node, next_suggested_step) for node-based character workflow."""
    return get_active_character_node(sheet), compute_next_suggested_step(sheet)


def format_character_sheet_summary(sheet: CharacterSheet) -> str:
    """Render a clean human-readable Markdown summary of the character sheet and next suggested step."""
    next_step = compute_next_suggested_step(sheet)
    atributos_str = (
        ", ".join(f"{k}: {v}" for k, v in sheet.atributos.items()) if sheet.atributos else "Pendiente"
    )
    lines = [
        "### Estado de tu Ficha de Personaje",
        f"- **Nombre**: {sheet.name or 'Pendiente'}",
        f"- **Raza / Linaje**: {sheet.raza_linaje or 'Pendiente'}",
        f"- **Atributos**: {atributos_str}",
        f"- **Talentos**: {', '.join(sheet.talentos) if sheet.talentos else 'Pendiente'}",
        f"- **Rasgos Positivos**: {', '.join(sheet.rasgos_positivos) if sheet.rasgos_positivos else 'Pendiente'}",
        f"- **Rasgos Negativos**: {', '.join(sheet.rasgos_negativos) if sheet.rasgos_negativos else 'Pendiente'}",
        f"- **Profesión**: {sheet.profesion or 'Pendiente'}",
        f"- **Hechizos**: {', '.join(sheet.hechizos) if sheet.hechizos else 'Pendiente'}",
        f"- **Aptitudes Heroicas**: {', '.join(sheet.aptitudes_heroicas) if sheet.aptitudes_heroicas else 'Pendiente'}",
        f"\n**Siguiente paso sugerido**: {next_step}",
    ]
    return "\n".join(lines)


_TOPIC_KEYWORDS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("raza_linaje", re.compile(r"\b(razas?|linajes?)\b")),
    (
        "atributos",
        re.compile(
            r"\b(atributos?|fuerza|destreza|constitucion|inteligencia|voluntad|sabiduria|carisma)\b"
        ),
    ),
    ("talentos", re.compile(r"\b(talentos?)\b")),
    ("rasgos", re.compile(r"\b(rasgos?)\b")),
    ("profesion", re.compile(r"\b(profesion|profesiones|oficios?)\b")),
    ("hechizos", re.compile(r"\b(hechizos?|conjuros?|magias?|habilidades?)\b")),
    ("aptitudes_heroicas", re.compile(r"\b(aptitud|aptitudes|heroicas?)\b")),
)


def build_character_consultation_notes(
    sheet: CharacterSheet,
    query: str,
    applied_changes: list[str] | None = None,
) -> list[str]:
    """Connect a player's rule/element consultation during character_creation with their active CharacterSheet."""
    norm_q = _norm(query)
    changes = applied_changes or []
    notes: list[str] = []

    detected_topics: list[str] = []
    for topic, pattern in _TOPIC_KEYWORDS:
        if pattern.search(norm_q):
            detected_topics.append(topic)

    # Check if the query specifically mentions any item or value already registered in the sheet
    already_registered_matches: list[str] = []
    if sheet.raza_linaje and len(_norm(sheet.raza_linaje)) >= 3 and _norm(sheet.raza_linaje) in norm_q:
        already_registered_matches.append(f"Raza / Linaje '{sheet.raza_linaje}'")
    if sheet.profesion and len(_norm(sheet.profesion)) >= 3 and _norm(sheet.profesion) in norm_q:
        already_registered_matches.append(f"Profesión '{sheet.profesion}'")
    for attr_k, attr_v in sheet.atributos.items():
        if _norm(attr_k) in norm_q:
            already_registered_matches.append(f"Atributo {attr_k}: {attr_v}")
    for tal in sheet.talentos:
        if len(_norm(tal)) >= 3 and _norm(tal) in norm_q:
            already_registered_matches.append(f"Talento '{tal}'")
    for rpos in sheet.rasgos_positivos:
        if len(_norm(rpos)) >= 3 and _norm(rpos) in norm_q:
            already_registered_matches.append(f"Rasgo positivo '{rpos}'")
    for rneg in sheet.rasgos_negativos:
        if len(_norm(rneg)) >= 3 and _norm(rneg) in norm_q:
            already_registered_matches.append(f"Rasgo negativo '{rneg}'")
    for hech in sheet.hechizos:
        if len(_norm(hech)) >= 3 and _norm(hech) in norm_q:
            already_registered_matches.append(f"Hechizo '{hech}'")
    for apt in sheet.aptitudes_heroicas:
        if len(_norm(apt)) >= 3 and _norm(apt) in norm_q:
            already_registered_matches.append(f"Aptitud heroica '{apt}'")

    if already_registered_matches and not changes:
        notes.append(
            "Elemento(s) consultado(s) que YA tienes registrado(s) en tu ficha activa: "
            + ", ".join(already_registered_matches)
            + "."
        )

    # Check topic-level status against current sheet fields
    for topic in detected_topics:
        if topic == "raza_linaje":
            if sheet.raza_linaje:
                notes.append(
                    f"Ya tienes asignado el campo Raza / Linaje: **{sheet.raza_linaje}** "
                    "(puedes reemplazarlo indicando `raza: <nueva raza>`)."
                )
            else:
                notes.append(
                    "Tu campo **Raza / Linaje** aún está pendiente; puedes elegir una opción del manual indicando `raza: <nombre>`."
                )
        elif topic == "profesion":
            if sheet.profesion:
                notes.append(
                    f"Ya tienes asignado el campo Profesión: **{sheet.profesion}** "
                    "(puedes cambiarla en cualquier momento con `profesion: <nueva profesión>`)."
                )
            else:
                notes.append(
                    "Tu campo **Profesión** está pendiente; puedes asignarla con `profesion: <nombre>`."
                )
        elif topic == "atributos":
            if sheet.atributos:
                attrs_fmt = ", ".join(f"{k}: {v}" for k, v in sheet.atributos.items())
                notes.append(
                    f"Ya tienes atributos registrados en tu ficha ({attrs_fmt}). "
                    "Puedes añadir o actualizar valores indicando, por ejemplo, `Fuerza 3, Inteligencia 2` "
                    "(recuerda los techos del manual: Novato ≤ 3, Normal ≤ 6)."
                )
            else:
                notes.append(
                    "Aún no tienes **Atributos** registrados en tu ficha; puedes asignarlos con pares como "
                    "`Fuerza 2, Destreza 3` (techos del manual: Novato ≤ 3, Normal ≤ 6)."
                )
        elif topic == "talentos":
            if sheet.talentos:
                notes.append(
                    f"Ya tienes talentos registrados: **{', '.join(sheet.talentos)}**. "
                    "Puedes actualizar tu lista con `talentos: <talento 1>, <talento 2>`."
                )
            else:
                notes.append(
                    "El campo **Talentos** está pendiente en tu ficha; puedes asignarlos con `talentos: <lista>`."
                )
        elif topic == "rasgos":
            if sheet.rasgos_positivos or sheet.rasgos_negativos:
                pos_str = ", ".join(sheet.rasgos_positivos) if sheet.rasgos_positivos else "ninguno"
                neg_str = ", ".join(sheet.rasgos_negativos) if sheet.rasgos_negativos else "ninguno"
                notes.append(
                    f"Ya tienes rasgos asignados en tu ficha (Positivos: **{pos_str}** | Negativos: **{neg_str}**). "
                    "Puedes modificarlos con `rasgos positivos: ...` o `rasgos negativos: ...`."
                )
            else:
                notes.append(
                    "Aún no has asignado **Rasgos** en tu ficha; puedes definirlos con `rasgos positivos: <nombre>` y/o `rasgos negativos: <nombre>`."
                )
        elif topic == "hechizos":
            if sheet.hechizos:
                notes.append(
                    f"Ya tienes hechizos registrados en tu ficha: **{', '.join(sheet.hechizos)}**. "
                    "Puedes actualizarlos con `hechizos: <hechizo 1>, <hechizo 2>`."
                )
            else:
                notes.append(
                    "Tu lista de **Hechizos** está pendiente; puedes registrarlos con `hechizos: <lista separada por comas>`."
                )
        elif topic == "aptitudes_heroicas":
            if sheet.aptitudes_heroicas:
                notes.append(
                    f"Ya tienes aptitudes heroicas registradas: **{', '.join(sheet.aptitudes_heroicas)}**. "
                    "Puedes actualizarlas con `aptitudes heroicas: <lista>`."
                )
            else:
                notes.append(
                    "El campo **Aptitudes Heroicas** está pendiente; puedes asignarlo con `aptitudes heroicas: <nombre>`."
                )

    # Provide a concise summary of existing sheet context so the rule explanation connects with their build
    registered_summary: list[str] = []
    if sheet.raza_linaje:
        registered_summary.append(f"Raza/Linaje={sheet.raza_linaje}")
    if sheet.atributos:
        attrs_short = ", ".join(f"{k} {v}" for k, v in sheet.atributos.items())
        registered_summary.append(f"Atributos=({attrs_short})")
    if sheet.talentos:
        registered_summary.append(f"Talentos=[{', '.join(sheet.talentos)}]")
    if sheet.rasgos_positivos or sheet.rasgos_negativos:
        all_traits = [*sheet.rasgos_positivos, *(f"{r} (-)" for r in sheet.rasgos_negativos)]
        registered_summary.append(f"Rasgos=[{', '.join(all_traits)}]")
    if sheet.profesion:
        registered_summary.append(f"Profesión={sheet.profesion}")
    if sheet.hechizos:
        registered_summary.append(f"Hechizos=[{', '.join(sheet.hechizos)}]")
    if sheet.aptitudes_heroicas:
        registered_summary.append(f"Aptitudes=[{', '.join(sheet.aptitudes_heroicas)}]")

    if registered_summary:
        notes.append(
            "Perfil actual registrado para contrastar sinergias y requisitos del manual: "
            + " | ".join(registered_summary)
            + "."
        )
    elif not notes:
        notes.append(
            "Tu ficha activa aún está en blanco; cualquier opción del manual que elijas servirá como punto de partida."
        )

    return notes


def apply_non_linear_updates(sheet: CharacterSheet, query: str) -> tuple[CharacterSheet, list[str]]:
    """Extract and apply non-linear field modifications in any order onto a copy of CharacterSheet."""
    updated = sheet.model_copy(deep=True)
    changes: list[str] = []

    name_match = NAME_RE.search(query)
    if name_match:
        val = name_match.group(1).strip()
        if val:
            updated.name = val
            changes.append(f"nombre={val}")

    raza_match = RAZA_RE.search(query)
    if raza_match:
        val = raza_match.group(1).strip()
        if val and _norm(val) not in ("cual", "cuales", "que", "disponibles", "del manual"):
            updated.raza_linaje = val
            changes.append(f"raza_linaje={val}")

    prof_match = PROFESION_RE.search(query)
    if prof_match:
        val = prof_match.group(1).strip()
        if val and _norm(val) not in ("cual", "cuales", "que", "disponibles", "del manual"):
            updated.profesion = val
            changes.append(f"profesion={val}")

    attr_matches = ATRIBUTO_PAIR_RE.findall(query)
    if attr_matches:
        for attr_name, attr_val in attr_matches:
            key = attr_name.strip().capitalize()
            raw_val = int(attr_val)
            clamped_val = max(MIN_ATTRIBUTE_VALUE, min(raw_val, MAX_ATTRIBUTE_VALUE))
            updated.atributos[key] = clamped_val
            if clamped_val != raw_val:
                changes.append(f"atributo {key}={clamped_val} (ajustado al rango {MIN_ATTRIBUTE_VALUE}-{MAX_ATTRIBUTE_VALUE})")
            else:
                changes.append(f"atributo {key}={clamped_val}")

    tal_match = TALENTOS_RE.search(query)
    if tal_match:
        items = _split_list_items(tal_match.group(1))
        if items:
            deduped: list[str] = []
            seen_tal: set[str] = set()
            for item in items:
                norm_item = _norm(item)
                if norm_item and norm_item not in seen_tal:
                    seen_tal.add(norm_item)
                    deduped.append(item)
            if len(deduped) > MAX_TALENTS_COUNT:
                deduped = deduped[:MAX_TALENTS_COUNT]
                updated.talentos = deduped
                changes.append(f"talentos={deduped} (limitado a máximo {MAX_TALENTS_COUNT})")
            else:
                updated.talentos = deduped
                changes.append(f"talentos={deduped}")

    rpos_match = RASGOS_POS_RE.search(query)
    if rpos_match:
        items = _split_list_items(rpos_match.group(1))
        if items:
            updated.rasgos_positivos = items
            changes.append(f"rasgos_positivos={items}")

    rneg_match = RASGOS_NEG_RE.search(query)
    if rneg_match:
        items = _split_list_items(rneg_match.group(1))
        if items:
            updated.rasgos_negativos = items
            changes.append(f"rasgos_negativos={items}")

    hech_match = HECHIZOS_RE.search(query)
    if hech_match:
        items = _split_list_items(hech_match.group(1))
        if items:
            updated.hechizos = items
            changes.append(f"hechizos={items}")

    apt_match = APTITUDES_RE.search(query)
    if apt_match:
        items = _split_list_items(apt_match.group(1))
        if items:
            updated.aptitudes_heroicas = items
            changes.append(f"aptitudes_heroicas={items}")

    if changes:
        updated.updated_at = datetime.now(timezone.utc)

    return updated, changes


def resolve_character_turn(
    session_key: str,
    query: str,
    current_sheet: CharacterSheet | None,
    pending_reset_confirmation: bool,
) -> CharacterTurnResolution:
    """Process reset requests/confirmations or non-linear updates on the active 1:1 CharacterSheet."""
    norm = _norm(query)
    sheet = current_sheet or CharacterSheet(session_key=session_key)

    # 1. If awaiting reset confirmation, check confirm vs cancel
    if pending_reset_confirmation:
        if RESET_CONFIRM_RE.search(norm):
            new_sheet = CharacterSheet(session_key=session_key)
            summary = format_character_sheet_summary(new_sheet)
            return CharacterTurnResolution(
                sheet=new_sheet,
                pending_reset_confirmation=False,
                requires_reset_Archive=True,
                is_pure_sheet_action=True,
                applied_changes=["ficha_reiniciada"],
                direct_response=(
                    "Tu ficha anterior ha sido archivada y hemos iniciado una nueva ficha de personaje en blanco.\n\n"
                    f"{summary}"
                ),
            )
        if RESET_CANCEL_RE.search(norm):
            summary = format_character_sheet_summary(sheet)
            return CharacterTurnResolution(
                sheet=sheet,
                pending_reset_confirmation=False,
                requires_reset_Archive=False,
                is_pure_sheet_action=True,
                applied_changes=["reinicio_cancelado"],
                direct_response=f"Reinicio cancelado. Conservamos tu ficha activa actual.\n\n{summary}",
            )

    # 2. Check if user is requesting a new/reset character while an active sheet already has progress
    if RESET_REQUEST_RE.search(norm) and not RESET_CONFIRM_RE.search(norm):
        if current_sheet is not None and current_sheet.has_any_progress():
            summary = format_character_sheet_summary(current_sheet)
            return CharacterTurnResolution(
                sheet=current_sheet,
                pending_reset_confirmation=True,
                requires_reset_Archive=False,
                is_pure_sheet_action=True,
                applied_changes=[],
                direct_response=(
                    "Ya tienes una ficha de personaje activa en esta sesión. "
                    "¿Confirmas que deseas archivar y reemplazar tu ficha actual para crear un nuevo personaje? "
                    "(Responde **\"confirmo nuevo personaje\"** o **\"cancelar\"**).\n\n"
                    f"{summary}"
                ),
            )

    # 3. Check if user just wants to view their current sheet
    if VIEW_ONLY_SHEET_RE.match(norm):
        summary = format_character_sheet_summary(sheet)
        return CharacterTurnResolution(
            sheet=sheet,
            pending_reset_confirmation=False,
            requires_reset_Archive=False,
            is_pure_sheet_action=True,
            applied_changes=[],
            direct_response=summary,
        )

    # 4. Extract any non-linear updates in the query and build consultation notes connecting rules with the active sheet
    updated_sheet, changes = apply_non_linear_updates(sheet, query)
    notes = build_character_consultation_notes(updated_sheet, query, applied_changes=changes)
    return CharacterTurnResolution(
        sheet=updated_sheet,
        pending_reset_confirmation=False,
        requires_reset_Archive=False,
        is_pure_sheet_action=False,
        applied_changes=changes,
        direct_response=None,
        consultation_notes=notes,
        current_node=get_active_character_node(updated_sheet),
    )
