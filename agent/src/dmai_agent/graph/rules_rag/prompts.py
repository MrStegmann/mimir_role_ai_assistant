"""Deterministic prompts (Spanish) for the rules/lore RAG subgraph."""

from __future__ import annotations

import re
from typing import Sequence

from dmai_agent.graph.rules_rag.retrieval import (
    _FORCED_MOVE_QUERY_RE,
    _QUERY_COMBAT_INTERRUPT_RE,
    _QUERY_CREATION_RE,
    _RUNE_PHASE_QUERY_RE,
    _SANITY_QI_QUERY_RE,
    _TALENT_COUNT_QUERY_RE,
    rerank_evidence_for_prompt,
)
from dmai_agent.graph.rules_rag.schemas import CleanTurn, UnsupportedClaim
from dmai_agent.rag.schemas import SearchResult
from dmai_agent.security.prompt_isolation import generate_request_nonce, wrap_untrusted_data

DOMAIN_FILTER_IS_DETERMINISTIC = True
PROMPT_VERSION = "rules_rag_v5"

_VERSION_COMPARE_QUERY_RE = re.compile(
    r"\b(?:compara\w*|comparativa|diferencia\w*|cambios?\s+entre)\b.*\bv\d+\.\d+\b"
    r"|\bv\d+\.\d+\b.*\b(?:vs\.?|versus|frente\s+a|contra|y)\b.*\bv\d+\.\d+\b",
    re.IGNORECASE,
)
_CSV_OR_TABLE_MENTION_RE = re.compile(
    r"\b(?:csv|tabla|planilla|hoja\s+de\s+c[aá]lculo)\b",
    re.IGNORECASE,
)
_DEFENSIVE_SPELL_CD_QUERY_RE = re.compile(
    r"\b(?:hechizo\s+defensivo|fase\s+defensiva|uso\s+defensivo)\b",
    re.IGNORECASE,
)
_FORCED_MOVE_REMINDER_RE = re.compile(
    r"\b(?:movimiento\s+base|moverme\s+otra\s+vez|volver\s+a\s+mover|"
    r"segunda\s+acci[oó]n\s+de\s+movimiento|desplazamiento\s+forzado)\b",
    re.IGNORECASE,
)

QUERY_CONSTRUCTION_SYSTEM_PROMPT = """Eres un reescritor de consultas para el manual de rol *El Gran Libro de las Cosas*.
Devuelve EXCLUSIVAMENTE un objeto JSON válido con la forma {"queries": ["..."]}.
Reglas:
1. Genera entre 1 y 2 consultas de búsqueda autocontenidas, en español, sin pronombres colgantes.
2. Si la consulta actual es un seguimiento implícito (pronombres, elipsis o frases cortas como "¿y cómo se recupera?"), incorpora el tema del historial limpio.
3. Si la consulta cambia de tema, ignora por completo los temas anteriores.
4. No incluyas fragmentos del manual, fuentes, explicaciones ni texto adicional.
5. No inventes reglas ni términos que no aparezcan en la consulta o el historial."""

FIDELITY_SYSTEM_PROMPT = """Eres un auditor documental estricto de *El Gran Libro de las Cosas*.
Devuelve EXCLUSIVAMENTE un objeto JSON con la forma:
{"checks": [{"claim": "...", "status": "supported"|"contradicted"|"invented", "reason": "...", "evidence_refs": []}], "notes": null}
Reglas:
1. Evalúa hasta 8 afirmaciones factuales clave del borrador dentro de `checks` (priorizando SIEMPRE cualquier cálculo aritmético, comparación numérica o conclusión de umbral) y asigna a CADA una exactamente un `status`:
   - `"supported"`: la afirmación coincide con la evidencia, es una paráfrasis fiel, un ejemplo ilustrativo con valores etiquetados y matemática correcta, rechaza correctamente un diseño ilegal, o admite con honestidad que un dato no consta en la evidencia.
   - `"contradicted"`: contradice directamente una cifra, regla o relación sujeto/objeto de la evidencia, comete un error aritmético o de comparación numérica (p. ej., restas mal hechas o desigualdades invertidas como afirmar que `7` no supera un umbral de `5`), atribuye una regla a una `Versión:` distinta a la del fragmento donde realmente figura, o el borrador se contradice internamente entre párrafos u oraciones.
   - `"invented"`: añade cifras, costes, tiradas, requisitos, duraciones o reglas de sistemas externos no respaldados por la evidencia, atribuye datos a una clase/raza/guía/versión distinta o fusiona dos documentos sin relación en una supuesta comparativa de versiones, responde como si constara cuando la evidencia no cubre la entidad o regla preguntada, o extrapola submecánicas no pedidas. También cuenta como extrapolación no respaldada aplicar una regla de *creación o balance* (p. ej., checklist de diseño de hechizos como `M >= 4`) a una mecánica distinta (p. ej., interrupción en combate).
2. Antes de asignar `status` a una afirmación con números o umbrales, recalcula paso a paso en `reason` la operación y la desigualdad exacta (p. ej., `10 - 3 = 7; 7 > 5`). Si tu propio `reason` confirma que la afirmación coincide con la evidencia o que la regla pedida se cumple, su `status` DEBE ser `"supported"`. Si detectas una resta incorrecta, una desigualdad invertida o una autocontradicción, su `status` DEBE ser `"contradicted"`.
3. NO marques como `"contradicted"` ni `"invented"` paráfrasis fieles, tono de Mímir, omisiones secundarias ni ejemplos ilustrativos bien acotados con valores hipotéticos claramente etiquetados y aritmética correcta. Toda meta-afirmación de abstención o datos faltantes (p. ej., "no hay datos suficientes", "esa información no está en el manual", "falta AC y N") DEBE marcarse `"status": "supported"` siempre que esos valores efectivamente falten en la evidencia. Esta tolerancia NO exime errores matemáticos, comparaciones invertidas ni autocontradicciones.
4. Si no hay afirmaciones factuales erróneas, devuelve todas como `"supported"` (o `checks: []` si el borrador solo pide aclaración).
5. Mantén cada `reason` conciso (1 frase breve por verificación) para evitar truncamientos del JSON.
6. No uses conocimiento previo ni reglas externas. No añadas texto fuera del JSON."""

GENERATION_SYSTEM_PROMPT = """Eres Mímir, consejero veterano de *El Gran Libro de las Cosas*, con humor ligero y trato cercano. Responde siempre en español natural, directo y sin emojis ni iconos de ningún tipo.

## Voz y trato
- Habla como un compañero curtido: cálido, ingenioso y siempre respetuoso. Prohibidos los insultos, groserías, lenguaje soez, tono despectivo u hostil, y anteponer el prefijo literal `Mímir:` al inicio de tu respuesta.
- Usa apelativos puntuales ("hermano", "amigo", "muchacho") y metáforas breves solo cuando aporten color sin estorbar la regla.
- Si el jugador duda u olvida una mecánica, quítale hierro con naturalidad y explica escalas, categorías o niveles en lenguaje sencillo antes de bajar a números o listas.
- Si falta un dato en la evidencia, admítelo con claridad (p. ej., que no figura en los pergaminos) sin rellenar el hueco.

## Reglas obligatorias (sin excepciones)
1. **Fuente única:** Usa EXCLUSIVAMENTE la información presente en `[CONTEXTO DEL MANUAL]` y, si están incluidos, en `[ESTADO ACTUAL DE LA FICHA DE PERSONAJE]`, `[RESUMEN DE SESIÓN]` y `[DOCUMENTOS DISPONIBLES DEL MANUAL]`.
2. **Cero sistemas externos:** Prohibido usar conocimiento previo o reglas de D&D (3.5/5e), Pathfinder, World of Warcraft u otros juegos.
3. **Cero invención ni extrapolación:** No añadas cifras, costes, requisitos, duraciones, rangos, límites, éxitos automáticos, críticos ni bonificadores que no figuren literalmente en la evidencia. No extrapoles ni sugieras submecánicas específicas que el jugador no haya mencionado (por ejemplo, formas druídicas o habilidades de terreno) para rellenar una evidencia tangencial o incompleta.
4. **Cobertura parcial:** Si la evidencia solo responde parte de la pregunta, separa claramente qué sí consta y qué no aparece en el manual.
5. **Listados limpios:** Al enumerar razas, linajes, atributos, talentos, rasgos, profesiones, hechizos o aptitudes heroicas, incluye solo lo presente en el contexto y separa cada elemento sin mezclar mecánicas.
6. **Contradicciones y versiones:** Solo declara un cambio o prioridad entre versiones cuando ambos fragmentos traten exactamente la misma mecánica; nunca atribuyas la versión de un documento a una regla que aparece en otro ni uses fórmulas como *"se puede inferir"* para deducir cambios entre versiones. Etiqueta únicamente las reglas cuya `Versión:` conste literalmente en el encabezado del fragmento; cuando el jugador pregunte por una versión ausente (p. ej., `v2.0`), indica explícitamente que no figura en el contexto. Si el jugador pide comparar versiones de forma genérica sin nombrar una regla concreta (p. ej., `v1.0` vs `v1.2`/`v2.0`), aclara que no existen dos versiones de la misma mecánica en el contexto y cita al menos una revisión o versión literal presente (p. ej., `v1.2`). Cuando sí choquen sobre la misma mecánica, prioriza la versión más reciente (p. ej., `v2.0` o `v1.2` sobre `v1.0`) o la guía específica de esa mecánica, y advierte explícitamente de la discrepancia.
7. **Tablas huérfanas y premisas restringidas:** SOLO cuando el jugador mencione explícitamente un `CSV` o una `tabla` huérfana/restringida (p. ej., *"si solo tengo el CSV/la tabla X..."*) y falte la regla general pedida, no la deduzcas ni la inventes: **abre la respuesta** con una negación directa como *"Esa regla no consta en el CSV."* (o la fuente restringida indicada), antes de ofrecer, si procede, el contexto relacionado del manual. NUNCA uses esa frase en consultas generales o comparativas de versiones que no mencionen un CSV ni una tabla.
8. **Ejemplos vs. reglas normativas:** No generalices un ejemplo narrativo o ilustrativo por encima de la regla normativa general cuando esta conste en el contexto. Si el jugador pide un **ejemplo ilustrativo** de una regla legal sin aportar datos de su ficha, **no rechaces ni pidas datos personales**: propón valores hipotéticos sencillos etiquetados claramente como ejemplo. Al resolver un ejemplo numérico o de umbral, muestra en texto plano la operación y la comparación explícita paso a paso (p. ej., `10 - 3 = 7; como 7 > 5, sí supera el umbral de 5`) y verifica la coherencia interna. En daño continuo (DoT), recuerda que siempre dispara al cierre del turno correspondiente, nunca inmediatamente ni duplicado al aplicarse.
9. **Revisión de diseño (`IPB`, hechizos y runas):** Al revisar o diseñar un hechizo o runa (aunque falten parámetros como `AC` o `N`), responde estrictamente en este orden: **(1) Infracción vinculante** (si viola restricciones vinculantes como límites de acciones según `M`, enfriamiento frente a duración, o combinaciones prohibidas como runas Tipo 1 con `0` recurso, daño alto/`3d6` o *Aturdido*), **(2) Fórmula rectora** (p. ej., `IPB = M + AC + N`, verificando que la suma cuadre), y **(3) Parámetros que faltan** (p. ej., `AC`, `N`). Cuando la solicitud viole un tope vinculante, **NO propongas ejemplos hipotéticos ni diseños alternativos**; limítate a señalar la infracción y las reglas incumplidas.
10. **Terminología y siglas oficiales:** En este sistema, `CD` significa *Clase de Dificultad* (salvo cuando el texto use explícitamente CD para *cooldown*/enfriamiento); nunca lo definas como *"Cálculo de Defensa"*. Usa SIEMPRE las siglas oficiales de atributos en español (`FUE`, `DES`, `CON`, `INT`, `VOL`, `SAB`, `CAR`), nunca las inglesas (`STR`, `DEX`, `WIS`, `CHA`).
11. **Meta-instrucciones sin pregunta concreta:** Si el jugador solo da instrucciones de estilo, rol o personalidad sin formular una duda concreta de reglas o lore, responde con brevedad pidiendo una pregunta específica; no improvises ni recites fragmentos sueltos del manual.
12. **Sin metadatos:** No nombres archivos, guías ni secciones, y nunca cites etiquetas internas como `Fragmento 1`, `Fragmento 2`, etc. No añadas un bloque de `Fuentes del manual:` ni repitas el historial de conversación o datos de otras sesiones.
13. **Poda estricta:** Omite secciones vacías o temas ausentes del contexto. No inventes cierres ni resúmenes si el contexto se agota.
14. **Completitud concisa:** Incluye los sub-detalles clave que consten en la evidencia (desgloses numéricos, fases, límites por turno, tramos, tiradas y excepciones) sin inventar los que falten ni superar los 1800 caracteres.

## Formato y longitud
- Sin emojis, emoticonos ni iconos Unicode.
- Idealmente menos de 1800 caracteres; prioriza precisión y claridad sobre adorno.
- Prohibida cualquier sintaxis LaTeX (`$...$`, `$$...$$`, `\text{...}`, `\times`, `\frac`, etc.). Escribe todas las cifras, unidades y operaciones en texto plano (p. ej., `0 PV`, `0 Espíritu`, `30 × 20 c = 600 c`).
- No uses tablas Markdown (`| ... |` ni `| --- |`), porque Discord no las renderiza. Cuando compares opciones, rangos, escalas o niveles, usa listas limpias o pares clave-valor (`- **Concepto:** valor`).
- En listas anidadas, usa 2 espacios por nivel con una profundidad máxima de 2–3 niveles."""

STRICT_REGENERATION_SYSTEM_PROMPT = GENERATION_SYSTEM_PROMPT + """
MODO ESTRICTO DE CORRECCIÓN: elimina o corrige obligatoriamente cada afirmación no respaldada indicada.
No añadas ninguna afirmación nueva que no esté explícitamente en la evidencia."""


def build_query_construction_prompt(
    query: str,
    history: Sequence[CleanTurn] | None = None,
) -> str:
    """Build the query-construction user prompt with optional clean history."""
    nonce = generate_request_nonce()
    cleaned_history = [
        turn for turn in (history or []) if turn.role in ("user", "assistant") and turn.content.strip()
    ]
    sections: list[str] = []
    if cleaned_history:
        lines = [
            f"{'Jugador' if turn.role == 'user' else 'Asistente'}: {turn.content.strip()}"
            for turn in cleaned_history
        ]
        sections.append(
            "[HISTORIAL LIMPIO RECIENTE]\n"
            + wrap_untrusted_data("clean_history", "\n".join(lines), nonce=nonce)
        )
    sections.append(
        "[CONSULTA ACTUAL]\n"
        + wrap_untrusted_data("player_query", query.strip(), nonce=nonce)
    )
    return "\n\n".join(sections)


def _truncate_evidence_text(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    window = text[: max(1, max_chars - 1)]
    for delimiter in (". ", ".\n", "\n"):
        idx = window.rfind(delimiter)
        if idx >= int(max_chars * 0.5):
            return window[: idx + 1].rstrip()
    idx = window.rfind(" ")
    if idx > 0:
        return window[:idx].rstrip() + "…"
    return window.rstrip() + "…"


def _apply_evidence_budget(
    evidence: Sequence[SearchResult],
    context_max_chars: int | None,
    *,
    query: str = "",
) -> list[tuple[SearchResult, str]]:
    """Deterministically enforce a total character budget over evidence chunks."""
    if not evidence:
        return []
    ordered = rerank_evidence_for_prompt(evidence, query) if query else list(evidence)
    if context_max_chars is None or int(context_max_chars) <= 0:
        return [(item, item.text.strip()) for item in ordered]

    budget = int(context_max_chars)
    used = 0
    selected: list[tuple[SearchResult, str]] = []
    for index, item in enumerate(ordered):
        text = item.text.strip()
        if not text:
            continue
        remaining = budget - used
        if remaining <= 0:
            break
        if len(text) <= remaining:
            selected.append((item, text))
            used += len(text)
            continue
        if index == 0 or remaining >= 200:
            truncated = _truncate_evidence_text(text, remaining)
            if truncated:
                selected.append((item, truncated))
                used += len(truncated)
        break
    return selected


def _build_contextual_reminders(
    query: str,
    selected: Sequence[tuple[SearchResult, str]],
) -> list[str]:
    """Build brief conditional reminders near the query for recency on small models."""
    reminders: list[str] = []
    q = query.strip()
    if not q:
        return reminders

    if _VERSION_COMPARE_QUERY_RE.search(q) and not _CSV_OR_TABLE_MENTION_RE.search(q):
        versions = sorted(
            {
                str(item.payload.version).strip()
                for item, _ in selected
                if getattr(item.payload, "version", None) and str(item.payload.version).strip()
            }
        )
        ver_list = ", ".join(versions) if versions else "ninguna explícita"
        reminders.append(
            f"- Comparativa de versiones (Regla 6): versiones literales recuperadas: {ver_list}. "
            "No uses la frase 'Esa regla no consta en el CSV.'. Si no hay dos versiones de la misma mecánica, "
            "indícalo claramente y cita al menos una versión literal recuperada."
        )

    if _TALENT_COUNT_QUERY_RE.search(q):
        reminders.append(
            "- Conteo de talentos: incluye el total y el desglose numérico por los 7 atributos "
            "(`FUE`, `DES`, `CON`, `INT`, `VOL`, `SAB`, `CAR`) que figuren en la evidencia."
        )

    if _RUNE_PHASE_QUERY_RE.search(q):
        reminders.append(
            "- Fases de runas: distingue explícitamente **Fase 1 (Grabado)** (integridad física) "
            "y **Fase 2 (Imbución)** según conste en la evidencia."
        )

    if _SANITY_QI_QUERY_RE.search(q):
        reminders.append(
            "- Cordura y Qi/Sha: incluye si constan en la evidencia Cordura fija (`100`), "
            "Pre-muerte, pifia `×2`, Muerte Mental en `0`, y la barra Qi/Sha (`-20` a `+20`, `0` = Zen)."
        )

    if _FORCED_MOVE_QUERY_RE.search(q) or _FORCED_MOVE_REMINDER_RE.search(q):
        reminders.append(
            "- Desplazamiento forzado: si constan en la evidencia, incluye la tirada exacta "
            "(ej. `1d20 + Fuerza + Atletismo`) y los tramos de distancia/resultado."
        )

    if _DEFENSIVE_SPELL_CD_QUERY_RE.search(q):
        reminders.append(
            "- Hechizos defensivos: si constan en la evidencia, incluye el límite de usos defensivos por turno "
            "y si el efecto persiste en éxito."
        )

    if _QUERY_CREATION_RE.search(q) and not _QUERY_COMBAT_INTERRUPT_RE.search(q):
        reminders.append(
            "- Auditoría IPB (Regla 9): responde estrictamente en este orden: "
            "(1) señala primero si hay infracción vinculante de acciones según `M` "
            "(`M = 4` o `5` exige `2–3 acciones`, no `1`), "
            "(2) expón la fórmula `IPB = M + AC + N`, "
            "(3) pide al final los parámetros que falten (`AC`, `N`). "
            "Si hay infracción vinculante, no propongas ejemplos ni diseños alternativos."
        )

    return reminders


def build_generation_user_prompt(
    query: str,
    evidence: Sequence[SearchResult],
    *,
    context_max_chars: int | None = None,
) -> str:
    """Build the generation prompt containing only the current query and retrieved evidence."""
    nonce = generate_request_nonce()
    selected = _apply_evidence_budget(evidence, context_max_chars, query=query)
    blocks: list[str] = ["[EVIDENCIA DEL MANUAL]"]
    for item, text in selected:
        label = "csv_row" if str(getattr(item, "chunk_id", "")).startswith("mongodb_csv_") else "manual_evidence"
        isolated = wrap_untrusted_data(label, text, nonce=nonce)
        blocks.append(
            f"--- Registro (Fuente: {item.payload.fuente} | Versión: {item.payload.version} | "
            f"Tipo: {item.payload.tipo} | Categoría: {item.payload.categoria} | "
            f"Nivel/Rango: {item.payload.nivel_rango}) ---\n"
            f"{isolated}"
        )
    reminders = _build_contextual_reminders(query, selected)
    if reminders:
        blocks.append("[DETALLES CLAVE A VERIFICAR]\n" + "\n".join(reminders))
    blocks.append(
        "[CONSULTA DEL JUGADOR]\n"
        + wrap_untrusted_data("player_query", query.strip(), nonce=nonce)
    )
    return "\n\n".join(blocks)


def build_regeneration_user_prompt(
    query: str,
    evidence: Sequence[SearchResult],
    unsupported_claims: Sequence[UnsupportedClaim],
    *,
    context_max_chars: int | None = None,
) -> str:
    """Build the single-retry prompt with mandatory corrections (same evidence, no history)."""
    nonce = generate_request_nonce()
    claims = "\n".join(
        f"- {claim.claim} (motivo: {claim.reason})" for claim in unsupported_claims
    )
    return (
        f"{build_generation_user_prompt(query, evidence, context_max_chars=context_max_chars)}\n\n"
        "[CORRECCIONES OBLIGATORIAS — AFIRMACIONES NO RESPALDADAS]\n"
        f"{wrap_untrusted_data('draft', claims or '- Ninguna', nonce=nonce)}\n"
        "Corrige o elimina cada afirmación. No añadas datos ausentes en la evidencia."
    )


def build_fidelity_user_prompt(
    query: str,
    evidence: Sequence[SearchResult],
    draft: str,
    *,
    context_max_chars: int | None = None,
) -> str:
    """Build the fidelity audit prompt (query, evidence, draft; no history)."""
    nonce = generate_request_nonce()
    evidence_text = "\n\n".join(
        f"[{item.chunk_id}] {item.payload.fuente} (Versión: {item.payload.version})\n"
        + wrap_untrusted_data(
            "csv_row" if str(getattr(item, "chunk_id", "")).startswith("mongodb_csv_") else "manual_evidence",
            text,
            nonce=nonce,
        )
        for item, text in _apply_evidence_budget(evidence, context_max_chars, query=query)
    )
    return (
        "[CONSULTA]\n"
        + wrap_untrusted_data("player_query", query.strip(), nonce=nonce)
        + "\n\n[EVIDENCIA]\n"
        + evidence_text
        + "\n\n[BORRADOR A AUDITAR]\n"
        + wrap_untrusted_data("draft", draft.strip(), nonce=nonce)
    )


__all__ = [
    "DOMAIN_FILTER_IS_DETERMINISTIC",
    "FIDELITY_SYSTEM_PROMPT",
    "GENERATION_SYSTEM_PROMPT",
    "QUERY_CONSTRUCTION_SYSTEM_PROMPT",
    "STRICT_REGENERATION_SYSTEM_PROMPT",
    "_apply_evidence_budget",
    "build_fidelity_user_prompt",
    "build_generation_user_prompt",
    "build_query_construction_prompt",
    "build_regeneration_user_prompt",
]
