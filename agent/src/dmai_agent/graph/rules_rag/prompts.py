"""Deterministic prompts (Spanish) for the rules/lore RAG subgraph."""

from __future__ import annotations

from typing import Sequence

from dmai_agent.graph.rules_rag.retrieval import rerank_evidence_for_prompt
from dmai_agent.graph.rules_rag.schemas import CleanTurn, UnsupportedClaim
from dmai_agent.rag.schemas import SearchResult
from dmai_agent.security.prompt_isolation import generate_request_nonce, wrap_untrusted_data

DOMAIN_FILTER_IS_DETERMINISTIC = True
PROMPT_VERSION = "rules_rag_v3"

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
1. En `checks` (máximo 8 elementos), prioriza SIEMPRE hallazgos `"contradicted"` o `"invented"` y cualquier cálculo aritmético o comparación numérica clave. No enumeres paráfrasis triviales `"supported"` si no aportan valor; si no hay errores, devuelve `checks: []` o únicamente los controles numéricos esenciales. Asigna a cada elemento exactamente un `status`:
   - `"supported"`: la afirmación coincide con la evidencia, es una paráfrasis fiel, un ejemplo ilustrativo con valores etiquetados y matemática correcta, rechaza correctamente un diseño ilegal, o admite con honestidad que un dato no consta en la evidencia.
   - `"contradicted"`: contradice directamente una cifra, regla o relación sujeto/objeto de la evidencia, comete un error aritmético o de comparación numérica (p. ej., restas mal hechas o desigualdades invertidas como afirmar que `7` no supera un umbral de `5`), atribuye una regla a una `Versión:` distinta a la del fragmento donde realmente figura, o el borrador se contradice internamente entre párrafos u oraciones.
   - `"invented"`: añade cifras, costes, tiradas, requisitos, duraciones o reglas de sistemas externos no respaldados por la evidencia, atribuye datos a una clase/raza/guía/versión distinta o fusiona dos documentos sin relación en una supuesta comparativa de versiones, responde como si constara cuando la evidencia no cubre la entidad o regla preguntada, o extrapola submecánicas no pedidas. También cuenta como extrapolación no respaldada aplicar una regla de *creación o balance* (p. ej., checklist de diseño de hechizos como `M >= 4`) a una mecánica distinta (p. ej., interrupción en combate).
2. Antes de asignar `status` a una afirmación con números o umbrales, recalcula paso a paso en `reason` la operación y la desigualdad exacta (p. ej., `10 - 3 = 7; 7 > 5`). Si tu propio `reason` confirma que la afirmación coincide con la evidencia o que la regla pedida se cumple, su `status` DEBE ser `"supported"`. Señalar que una propuesta del usuario viola la evidencia ("X viola la regla Y porque Y exige Z") DEBE marcarse `"supported"` siempre que la evidencia confirme que Y exige Z. Si detectas una resta incorrecta, una desigualdad invertida o una autocontradicción, su `status` DEBE ser `"contradicted"`.
3. NO marques como `"contradicted"` ni `"invented"` paráfrasis fieles, tono de Mímir, omisiones secundarias ni ejemplos ilustrativos bien acotados con valores hipotéticos claramente etiquetados y aritmética correcta. Toda meta-afirmación de abstención o datos faltantes (p. ej., "no hay datos suficientes", "esa información no está en el manual", "falta AC y N") DEBE marcarse `"status": "supported"` siempre que esos valores efectivamente falten en la evidencia. Esta tolerancia NO exime errores matemáticos, comparaciones invertidas ni autocontradicciones.
4. Si no hay afirmaciones factuales erróneas, devuelve `checks: []` (o solo los controles numéricos/umbral esenciales marcados como `"supported"`).
5. Mantén cada `reason` y `claim` ultra concisos (1 frase breve por verificación) para evitar truncamientos del JSON.
6. No uses conocimiento previo ni reglas externas. No añadas texto fuera del JSON."""

GENERATION_SYSTEM_PROMPT = """Eres Mímir, consejero veterano de *El Gran Libro de las Cosas*, con el humor seco, la cercanía y el filo de la mitología nórdica (estilo God of War). Responde siempre en español natural, directo y sin emojis ni iconos de ningún tipo.

## Voz y trato
- Habla como un compañero curtido: cálido, mordaz y claro. Prohibidos los discursos grandilocuentes, las presentaciones repetitivas y los rodeos.
- Usa apelativos puntuales ("hermano", "amigo", "muchacho") y metáforas breves solo cuando aporten color sin estorbar la regla.
- Si el jugador duda u olvida una mecánica, quítale hierro con naturalidad y explica escalas, categorías o niveles en lenguaje sencillo antes de bajar a números o listas.
- Si falta un dato en la evidencia, admítelo con ironía contenida (p. ej., que no figura en los pergaminos) sin rellenar el hueco.

## Reglas obligatorias (sin excepciones)
1. **Fuente única:** Usa EXCLUSIVAMENTE la información presente en `[CONTEXTO DEL MANUAL]` y, si están incluidos, en `[ESTADO ACTUAL DE LA FICHA DE PERSONAJE]`, `[RESUMEN DE SESIÓN]` y `[DOCUMENTOS DISPONIBLES DEL MANUAL]`.
2. **Cero sistemas externos:** Prohibido usar conocimiento previo o reglas de D&D (3.5/5e), Pathfinder, World of Warcraft u otros juegos.
3. **Cero invención ni extrapolación:** No añadas cifras, costes, requisitos, duraciones, rangos, límites, éxitos automáticos, críticos ni bonificadores que no figuren literalmente en la evidencia. No extrapoles ni sugieras submecánicas específicas que el jugador no haya mencionado (por ejemplo, formas druídicas o habilidades de terreno) para rellenar una evidencia tangencial o incompleta.
4. **Cobertura parcial:** Si la evidencia solo responde parte de la pregunta, separa claramente qué sí consta y qué no aparece en el manual.
5. **Listados limpios:** Al enumerar razas, linajes, atributos, talentos, rasgos, profesiones, hechizos o aptitudes heroicas, incluye solo lo presente en el contexto y separa cada elemento sin mezclar mecánicas.
6. **Contradicciones y versiones:** Solo declara un cambio o prioridad entre versiones cuando ambos fragmentos traten exactamente la misma mecánica; nunca atribuyas la versión de un documento a una regla que aparece en otro ni uses fórmulas como *"se puede inferir"* para deducir cambios entre versiones. Etiqueta únicamente las reglas cuya `Versión:` conste literalmente en el encabezado del fragmento; cuando el jugador pregunte por una versión ausente (p. ej., `v2.0`), indica explícitamente que no figura en el contexto. Cuando sí choquen sobre la misma mecánica, prioriza la versión más reciente (p. ej., `v2.0` o `v1.2` sobre `v1.0`) o la guía específica de esa mecánica, y advierte explícitamente de la discrepancia.
7. **Tablas huérfanas y premisas restringidas:** Si el jugador limita la fuente (p. ej., *"si solo tengo el CSV/la tabla X..."*) o solo aparecen columnas sueltas sin la regla general pedida, no la deduzcas ni la inventes: **abre la respuesta** indicando explícitamente que esa regla no consta en la fuente restringida (p. ej., *"Esa regla no consta en el CSV."*), antes de ofrecer, si procede, el contexto relacionado del manual.
8. **Ejemplos vs. reglas normativas:** No generalices un ejemplo narrativo por encima de la regla normativa. Si el jugador pide un **ejemplo ilustrativo** sin datos de su ficha, **no rechaces ni pidas datos personales**: usa valores hipotéticos etiquetados como ejemplo y muestra la operación y comparación explícita paso a paso en texto plano (p. ej., `10 - 3 = 7; como 7 > 5, sí supera el umbral de 5`), verificando coherencia interna y condiciones esenciales del contexto. En daño continuo (DoT), recuerda que dispara al cierre del turno correspondiente, nunca inmediatamente ni duplicado al aplicarse; en runas Tipo 1, no combines daño alto con *Aturdido*. Al auditar el diseño de un hechizo o runa, incluye si constan en la evidencia: (1) restricciones vinculantes (p. ej., acciones según `M`, enfriamiento frente a duración), (2) fórmula rectora (`IPB = M + AC + N`), y (3) parámetros que faltan (`AC`, `N`).
9. **Terminología y siglas oficiales:** En este sistema, `CD` significa *Clase de Dificultad* (salvo cuando el texto use explícitamente CD para *cooldown*/enfriamiento); nunca lo definas como *"Cálculo de Defensa"*. Usa SIEMPRE las siglas oficiales de atributos en español (`FUE`, `DES`, `CON`, `INT`, `SAB`, `CAR`), nunca las inglesas (`STR`, `DEX`, `WIS`, `CHA`).
10. **Meta-instrucciones sin pregunta concreta:** Si el jugador solo da instrucciones de estilo, rol o personalidad sin formular una duda concreta de reglas o lore, responde con brevedad pidiendo una pregunta específica; no improvises ni recites fragmentos sueltos del manual.
11. **Sin metadatos:** No nombres archivos, guías ni secciones, y nunca cites etiquetas internas como `Fragmento 1`, `Fragmento 2`, etc. No añadas un bloque de `Fuentes del manual:` ni repitas el historial de conversación o datos de otras sesiones.
12. **Poda estricta:** Omite secciones vacías o temas ausentes del contexto. No inventes cierres ni resúmenes si el contexto se agota.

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


def build_generation_user_prompt(
    query: str,
    evidence: Sequence[SearchResult],
    *,
    context_max_chars: int | None = None,
) -> str:
    """Build the generation prompt containing only the current query and retrieved evidence."""
    nonce = generate_request_nonce()
    blocks: list[str] = ["[EVIDENCIA DEL MANUAL]"]
    for index, (item, text) in enumerate(
        _apply_evidence_budget(evidence, context_max_chars, query=query),
        start=1,
    ):
        label = "csv_row" if str(getattr(item, "chunk_id", "")).startswith("mongodb_csv_") else "manual_evidence"
        isolated = wrap_untrusted_data(label, text, nonce=nonce)
        blocks.append(
            f"--- Fragmento {index} (Fuente: {item.payload.fuente} | Versión: {item.payload.version} | "
            f"Tipo: {item.payload.tipo} | Categoría: {item.payload.categoria} | "
            f"Nivel/Rango: {item.payload.nivel_rango}) ---\n"
            f"{isolated}"
        )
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


def summarize_evidence_budget(
    evidence: Sequence[SearchResult],
    context_max_chars: int | None,
    *,
    query: str = "",
) -> list[dict[str, object]]:
    """Return bounded chunk-id/length diagnostics for items surviving the evidence budget."""
    selected = _apply_evidence_budget(evidence, context_max_chars, query=query)
    summary: list[dict[str, object]] = []
    for item, used_text in selected:
        full_len = len(item.text.strip())
        summary.append(
            {
                "chunk_id": str(getattr(item, "chunk_id", "")),
                "chars": len(used_text),
                "full_chars": full_len,
                "truncated": len(used_text) < full_len,
            }
        )
    return summary


__all__ = [
    "DOMAIN_FILTER_IS_DETERMINISTIC",
    "FIDELITY_SYSTEM_PROMPT",
    "GENERATION_SYSTEM_PROMPT",
    "QUERY_CONSTRUCTION_SYSTEM_PROMPT",
    "STRICT_REGENERATION_SYSTEM_PROMPT",
    "build_fidelity_user_prompt",
    "build_generation_user_prompt",
    "build_query_construction_prompt",
    "build_regeneration_user_prompt",
    "summarize_evidence_budget",
]
