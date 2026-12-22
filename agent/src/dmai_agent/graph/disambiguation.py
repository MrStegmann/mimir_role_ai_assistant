"""Pure deterministic HITL intent disambiguation helpers (rules vs. spells/abilities)."""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from dmai_agent.persistence.schemas import DisambiguationOption, PendingDisambiguation
from dmai_agent.rag.schemas import SearchResult

DisambiguationAction = Literal[
    "select_rules",
    "select_spell",
    "select_both",
    "cancel",
    "ambiguous_reply",
    "new_query",
]


class DisambiguationResolution(BaseModel):
    """Deterministic routing decision produced after evaluating a user's clarification reply."""

    model_config = ConfigDict(extra="forbid")

    action: DisambiguationAction
    selected_option: DisambiguationOption | None = None
    rules_query: str | None = None
    spell_options: list[DisambiguationOption] = Field(default_factory=list)
    reason: str = ""


def _strip_accents(text: str) -> str:
    return "".join(
        ch for ch in unicodedata.normalize("NFD", text) if unicodedata.category(ch) != "Mn"
    )


def _normalize_text(text: str) -> str:
    lowered = _strip_accents((text or "").lower())
    lowered = re.sub(r"[¿?¡!.,;:()\"'«»`]+", " ", lowered)
    return re.sub(r"\s+", " ", lowered).strip()


_LEADING_QUERY_PREFIX_RE = re.compile(
    r"^(?:"
    r"por favor\s+|"
    r"hola\s+|"
    r"oye\s+|"
    r"mimir\s+|"
    r"me puedes\s+(?:explicar|decir|contar|hablar|mostrar)\s+(?:sobre\s+|acerca de\s+|de\s+)?|"
    r"puedes\s+(?:explicarme|decirme|contarme|hablarme|mostrarme)\s+(?:sobre\s+|acerca de\s+|de\s+)?|"
    r"quiero saber\s+(?:sobre\s+|acerca de\s+|de\s+)?|"
    r"necesito saber\s+(?:sobre\s+|acerca de\s+|de\s+)?|"
    r"explicame\s+(?:como funciona\s+|que es\s+|sobre\s+|acerca de\s+)?|"
    r"cuentame\s+(?:sobre\s+|acerca de\s+|de\s+)?|"
    r"hablame\s+(?:sobre\s+|acerca de\s+|de\s+)?|"
    r"dime\s+(?:que es\s+|como funciona\s+|sobre\s+|acerca de\s+)?|"
    r"muestrame\s+(?:como funciona\s+|sobre\s+)?|"
    r"que es\s+|"
    r"que son\s+|"
    r"que significa\s+|"
    r"como funciona\s+|"
    r"como se usa\s+|"
    r"como se utiliza\s+|"
    r"como actua\s+|"
    r"informacion\s+(?:sobre\s+|acerca de\s+|de\s+)?|"
    r"info\s+(?:sobre\s+|acerca de\s+|de\s+)?|"
    r"detalles\s+(?:sobre\s+|acerca de\s+|de\s+)?|"
    r"resumen\s+(?:sobre\s+|acerca de\s+|de\s+)?"
    r")",
    re.IGNORECASE,
)

_LEADING_ARTICLE_RE = re.compile(r"^(?:el|la|los|las|un|una|unos|unas|del|de|al)\s+", re.IGNORECASE)

_EXPLICIT_SPELLS_RE = re.compile(
    r"\b(?:hechizo|hechizos|conjuro|conjuros|sortilegio|sortilegios|truco|trucos|spell|spells|habilidad|habilidades|aptitud|aptitudes)\b"
)
_EXPLICIT_RULES_RE = re.compile(
    r"\b(?:regla|reglas|mecanica|mecanicas|manual|sistema|lore|trasfondo|norma|normas|seccion|capitulo)\b"
)

_CANCEL_RE = re.compile(
    r"^(?:cancelar|cancela|dejalo|dejarlo|olvidalo|olvidar|nada|ninguna|ninguno|no importa|da igual dejalo|mejor no|salir)$"
)
_BOTH_RE = re.compile(
    r"\b(?:ambas|ambos|las dos|los dos|todo|todas|todos|las dos cosas|los dos temas|ambas cosas|ambas opciones)\b"
)
_VAGUE_REPLY_RE = re.compile(
    r"^(?:si|no|nose|no se|no se tu dime|tu dime|lo que quieras|cualquiera|me da igual|da igual|como quieras|no estoy seguro|no estoy segura|eh|hm+|hmm+|\?+|depende|tal vez|quizas|quiza|ni idea|no tengo ni idea|eligelo tu|elige tu)$"
)

_RULES_REPLY_RE = re.compile(
    r"\b(?:regla|reglas|mecanica|mecanicas|manual|sistema|lore|trasfondo|norma|normas)\b"
)
_SPELLS_REPLY_RE = re.compile(
    r"\b(?:hechizo|hechizos|conjuro|conjuros|sortilegio|sortilegios|habilidad|habilidades|aptitud|aptitudes|spell|spells)\b"
)

_ORDINAL_PATTERNS: tuple[tuple[int, re.Pattern[str]], ...] = (
    (1, re.compile(r"\b(?:1|uno|una|primero|primera|primer|opcion 1|la 1|el 1)\b")),
    (2, re.compile(r"\b(?:2|dos|segundo|segunda|opcion 2|la 2|el 2)\b")),
    (3, re.compile(r"\b(?:3|tres|tercero|tercera|tercer|opcion 3|la 3|el 3)\b")),
    (4, re.compile(r"\b(?:4|cuatro|cuarto|cuarta|opcion 4|la 4|el 4)\b")),
    (5, re.compile(r"\b(?:5|cinco|quinto|quinta|opcion 5|la 5|el 5)\b")),
)

_NEW_QUERY_INTERROGATIVE_RE = re.compile(
    r"^(?:como|cual|cuales|que|quien|quienes|donde|cuando|cuanto|cuanta|cuantos|cuantas|por que|explicame|dime|muestrame|cuentame|hablame|calcula|busca)\b"
)

_GENERIC_LABEL_STOPWORDS = frozenset(
    {
        "de", "del", "la", "las", "el", "los", "un", "una", "y", "o", "en",
        "sobre", "por", "para", "con", "manual", "regla", "reglas", "mecanica",
        "hechizo", "habilidad", "opcion", "seccion",
    }
)


def _extract_spell_name(row: dict[str, Any]) -> str:
    """Extract the cleanest display name for a MongoDB CSV spell/ability row."""
    for candidate_key in ("Nombre", "nombre", "Hechizo", "hechizo", "Habilidad", "habilidad", "Título", "Titulo", "title"):
        val = row.get(candidate_key)
        if val is not None and str(val).strip():
            return str(val).strip()
    for key, val in row.items():
        if str(key).startswith("_"):
            continue
        if val is not None and str(val).strip():
            return str(val).strip()
    return "Entrada sin nombre"


def _extract_rules_label(rules_docs: list[SearchResult], search_term: str) -> str:
    """Build a concise Spanish label for the rules option without leaking stats or excerpts."""
    term_display = search_term.strip() or "este tema"
    if term_display:
        term_display = term_display[0].upper() + term_display[1:] if len(term_display) > 1 else term_display.upper()

    if rules_docs:
        payload = getattr(rules_docs[0], "payload", None)
        fuente = str(getattr(payload, "fuente", "") or "").strip()
        if "::" in fuente:
            _, section = [p.strip() for p in fuente.split("::", 1)]
            section = re.sub(r"\s*\(Parte\s+\d+/\d+\)\s*$", "", section, flags=re.IGNORECASE).strip()
            if section and len(section) <= 72:
                return f"Regla / mecánica del manual: {section}"
    return f"Regla o mecánica de {term_display}"


def _clean_label_text(raw: str, max_len: int = 155) -> str:
    cleaned = re.sub(r"\s+", " ", (raw or "").strip())
    # Strip trailing parenthetical numeric stats if any accidentally appeared
    if len(cleaned) > max_len:
        cleaned = cleaned[: max_len - 3].rstrip() + "..."
    return cleaned or "Opción"


def extract_search_term(query: str) -> str:
    """Strip conversational Spanish prefixes, articles, and punctuation to obtain the core lookup term."""
    cleaned = _normalize_text(query)
    if not cleaned:
        return ""
    for _ in range(3):
        updated = _LEADING_QUERY_PREFIX_RE.sub("", cleaned).strip()
        if updated == cleaned:
            break
        cleaned = updated
    for _ in range(2):
        updated = _LEADING_ARTICLE_RE.sub("", cleaned).strip()
        if updated == cleaned:
            break
        cleaned = updated
    return cleaned.strip()


def detect_explicit_source(query: str) -> Literal["rules", "spells", None]:
    """Return 'rules' or 'spells' when the user already scoped their query to one source."""
    normalized = _normalize_text(query)
    if not normalized:
        return None
    has_rules = bool(_EXPLICIT_RULES_RE.search(normalized))
    has_spells = bool(_EXPLICIT_SPELLS_RE.search(normalized))
    if has_rules and not has_spells:
        return "rules"
    if has_spells and not has_rules:
        return "spells"
    return None


def build_disambiguation_options(
    rules_docs: list[SearchResult],
    spell_rows: list[tuple[dict[str, Any], dict[str, Any]]],
    search_term: str,
    max_total: int = 5,
) -> tuple[list[DisambiguationOption], int]:
    """Build 2..max_total options (1 'rules' + up to max_total-1 'spell_ability') and overflow count."""
    if not rules_docs or not spell_rows:
        return [], 0

    bounded_max = max(2, min(int(max_total), 5))
    max_spells = bounded_max - 1

    rules_label = _clean_label_text(_extract_rules_label(rules_docs, search_term))
    rules_target = (search_term or rules_label).strip()[:200]
    options: list[DisambiguationOption] = [
        DisambiguationOption(
            option_id=1,
            category="rules",
            label=rules_label,
            target_ref=rules_target,
            collection_name=None,
            source_hint="qdrant_rules",
        )
    ]

    dedup_names: set[str] = set()
    unique_spells: list[tuple[dict[str, Any], dict[str, Any], str]] = []
    for meta, row in spell_rows:
        spell_name = _extract_spell_name(row)
        norm_name = _normalize_text(spell_name)
        if not norm_name or norm_name in dedup_names:
            continue
        dedup_names.add(norm_name)
        unique_spells.append((meta, row, spell_name))

    if not unique_spells:
        return [], 0

    selected_spells = unique_spells[:max_spells]
    additional_matches_count = max(0, len(unique_spells) - len(selected_spells))

    for idx, (meta, _row, spell_name) in enumerate(selected_spells, start=2):
        collection_name = str(meta.get("collection_name") or "").strip() or None
        is_spell_col = (collection_name or "").lower() in {"spells", "hechizos", "conjuros"}
        kind_prefix = "Hechizo" if is_spell_col else "Habilidad"
        label = _clean_label_text(f"{kind_prefix}: {spell_name}")
        options.append(
            DisambiguationOption(
                option_id=idx,
                category="spell_ability",
                label=label,
                target_ref=spell_name[:200],
                collection_name=collection_name,
                source_hint=f"mongodb_csv:{collection_name}" if collection_name else "mongodb_csv",
            )
        )

    return options, additional_matches_count


def format_disambiguation_question(
    options: list[DisambiguationOption],
    additional_matches_count: int = 0,
) -> str:
    """Format a concise conversational Spanish clarification prompt with zero emojis or leaked stats."""
    if len(options) == 2:
        first, second = options[0], options[1]
        base = (
            f"¿Qué buscas exactamente? ¿{first.label} o {second.label}? "
            "También puedes responder 'ambas' si quieres ver las dos por separado."
        )
        if additional_matches_count > 0:
            base += f" (Hay {additional_matches_count} coincidencias adicionales en el catálogo.)"
        return base

    lines = ["Encontré coincidencias tanto en las reglas del manual como en hechizos o habilidades. ¿A cuál te refieres?"]
    for opt in options:
        lines.append(f"{opt.option_id}. {opt.label}")
    if additional_matches_count > 0:
        suffix = "coincidencia adicional" if additional_matches_count == 1 else "coincidencias adicionales"
        lines.append(f"(También hay {additional_matches_count} {suffix} en el catálogo.)")
    lines.append("Puedes indicarme el número, el nombre, 'ambas' o 'cancelar'.")
    return "\n".join(lines)


def format_disambiguation_retry(options: list[DisambiguationOption]) -> str:
    """Format a short follow-up reminder after a single vague or ambiguous reply."""
    lines = ["No estoy seguro de cuál prefieres. Elige una opción por número o nombre, o dime 'ambas' o 'cancelar':"]
    for opt in options:
        lines.append(f"{opt.option_id}. {opt.label}")
    return "\n".join(lines)


def _content_tokens(text: str) -> set[str]:
    norm = _normalize_text(text)
    return {tok for tok in norm.split() if len(tok) >= 3 and tok not in _GENERIC_LABEL_STOPWORDS}


def _match_option_by_name(normalized_reply: str, options: list[DisambiguationOption]) -> DisambiguationOption | None:
    """Match exact or high-confidence partial option names in accent/case-insensitive Spanish."""
    best_match: DisambiguationOption | None = None
    best_score = 0

    for opt in options:
        norm_target = _normalize_text(opt.target_ref)
        norm_label = _normalize_text(opt.label)
        # Direct full name containment
        if norm_target and len(norm_target) >= 3 and norm_target in normalized_reply:
            score = len(norm_target) + 10
            if score > best_score:
                best_score = score
                best_match = opt
            continue
        # Strip prefix like "hechizo:" / "regla / mecanica del manual:"
        short_label = norm_label.split(":", 1)[-1].strip() if ":" in opt.label else norm_label
        if short_label and len(short_label) >= 3 and short_label in normalized_reply:
            score = len(short_label) + 5
            if score > best_score:
                best_score = score
                best_match = opt

    return best_match


def resolve_disambiguation_reply(
    reply: str,
    pending: PendingDisambiguation,
) -> DisambiguationResolution:
    """Deterministically evaluate a user's free-text reply against PendingDisambiguation."""
    raw = (reply or "").strip()
    normalized = _normalize_text(raw)
    options = list(pending.options)
    rules_options = [opt for opt in options if opt.category == "rules"]
    spell_options = [opt for opt in options if opt.category == "spell_ability"]
    rules_query = (
        rules_options[0].target_ref
        if rules_options
        else pending.search_term or pending.original_query
    )

    # 1. Empty or ultra-short punctuation-only reply -> ambiguous
    if not normalized:
        return DisambiguationResolution(
            action="ambiguous_reply",
            reason="empty_reply",
        )

    # 2. Explicit cancellation
    if _CANCEL_RE.match(normalized):
        return DisambiguationResolution(
            action="cancel",
            reason="explicit_cancel",
        )

    # 3. Both sources requested
    if _BOTH_RE.search(normalized):
        return DisambiguationResolution(
            action="select_both",
            rules_query=rules_query,
            spell_options=spell_options,
            reason="explicit_both",
        )

    # 4. Vague / indecisive reply before keyword checks
    if _VAGUE_REPLY_RE.match(normalized):
        return DisambiguationResolution(
            action="ambiguous_reply",
            reason="vague_indecisive_reply",
        )

    # 5. Exact / partial option name match (prioritize concrete names over generic category words)
    has_rules_kw = bool(_RULES_REPLY_RE.search(normalized))
    has_spells_kw = bool(_SPELLS_REPLY_RE.search(normalized))
    named_match = _match_option_by_name(normalized, options)
    if named_match is not None and not (_NEW_QUERY_INTERROGATIVE_RE.match(normalized) and len(normalized.split()) >= 5):
        # Avoid matching a generic rules search_term (e.g., "karma") when the user explicitly says "el hechizo de karma"
        if not (has_spells_kw and not has_rules_kw and named_match.category == "rules"):
            if named_match.category == "rules":
                return DisambiguationResolution(
                    action="select_rules",
                    selected_option=named_match,
                    rules_query=named_match.target_ref,
                    reason="matched_rules_name",
                )
            return DisambiguationResolution(
                action="select_spell",
                selected_option=named_match,
                spell_options=[named_match],
                reason="matched_spell_name",
            )

    # 6. Explicit ordinal match (1..5, "la primera", "el 2", etc.)
    for opt_id, pattern in _ORDINAL_PATTERNS:
        if opt_id <= len(options) and pattern.search(normalized):
            # Guard against unrelated long questions containing a number (e.g. "qué pasa si saco 1 natural")
            if len(normalized.split()) <= 5:
                chosen = options[opt_id - 1]
                if chosen.category == "rules":
                    return DisambiguationResolution(
                        action="select_rules",
                        selected_option=chosen,
                        rules_query=chosen.target_ref,
                        reason="matched_ordinal_rules",
                    )
                return DisambiguationResolution(
                    action="select_spell",
                    selected_option=chosen,
                    spell_options=[chosen],
                    reason="matched_ordinal_spell",
                )

    # 7. Category keywords ("reglas"/"mecánica" vs. "hechizo"/"habilidad")

    if has_rules_kw and has_spells_kw:
        return DisambiguationResolution(
            action="select_both",
            rules_query=rules_query,
            spell_options=spell_options,
            reason="both_category_keywords",
        )

    if has_rules_kw and not has_spells_kw and rules_options:
        # Ensure it's a clarification reply, not a brand-new rules question about a different concept
        if not (_NEW_QUERY_INTERROGATIVE_RE.match(normalized) and len(normalized.split()) >= 5):
            chosen = rules_options[0]
            return DisambiguationResolution(
                action="select_rules",
                selected_option=chosen,
                rules_query=chosen.target_ref,
                reason="rules_category_keyword",
            )

    if has_spells_kw and not has_rules_kw and spell_options:
        if not (_NEW_QUERY_INTERROGATIVE_RE.match(normalized) and len(normalized.split()) >= 5):
            if len(spell_options) == 1:
                chosen = spell_options[0]
                return DisambiguationResolution(
                    action="select_spell",
                    selected_option=chosen,
                    spell_options=[chosen],
                    reason="spell_category_keyword",
                )
            return DisambiguationResolution(
                action="ambiguous_reply",
                reason="multiple_spell_options_unspecified",
            )

    # 8. Topic change detection (new question or unrelated multi-word message)
    reply_tokens = _content_tokens(normalized)
    pending_tokens = _content_tokens(pending.search_term)
    for opt in options:
        pending_tokens |= _content_tokens(opt.target_ref)
        pending_tokens |= _content_tokens(opt.label)

    if _NEW_QUERY_INTERROGATIVE_RE.match(normalized) and not (reply_tokens & pending_tokens):
        return DisambiguationResolution(
            action="new_query",
            reason="interrogative_topic_change",
        )
    if len(reply_tokens) >= 2 and not (reply_tokens & pending_tokens):
        return DisambiguationResolution(
            action="new_query",
            reason="unrelated_topic_change",
        )

    # 9. Fallback: ambiguous reply
    return DisambiguationResolution(
        action="ambiguous_reply",
        reason="unrecognized_reply",
    )
