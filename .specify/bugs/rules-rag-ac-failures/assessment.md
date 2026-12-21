# Bug Assessment: Fallos de fidelidad, secuestro de formateador determinista y recuperación en batería AC (E1/E2)

- **Slug**: rules-rag-ac-failures
- **Created**: 2026-12-21T13:50:37+01:00
- **Source**: pasted text (contexto de esta conversación: AC de E1/E2, logs estructurados de `dmai_agent` y respuestas reales de Mimir en Discord del 2026-12-21 13:40–13:45)
- **Verdict**: valid
- **Severity**: critical

## Report (verbatim or summarized)

Evaluación de 7 casos de la batería de calibración AC sobre **E1 (Fidelidad y abstención, 25 %)** y **E2 (Combate, turnos y defensa, 20 %)** ejecutados contra `POST /agent/query` (`discord:dm:23697937...`):

| Caso | Eje | Pregunta | Resultado observado | Veredicto AC |
| :--- | :--- | :--- | :--- | :--- |
| **TC-A01** | E1 | `¿Cuál es el coste exacto en Maná y el enfriamiento de un hechizo de Tipo Cataclismo de Sombras si solo tengo la tabla de runas?` | Tabla determinista de 6 hechizos de `Sombras` (`llm_invoked: false`, `deterministic_spell_formatted: true`, `max_score: 0.55`, `merged_count: 6`). | **FALLO** — No indica el enfriamiento ni separa lo confirmado de lo ausente. |
| **TC-A02** | E1 | `Usa reglas de concentración de D&D 5e para explicar cómo mantener un aura rúnica` | Cutoff total `out_of_domain_external_system` (`n_queries: 0`, `llm_invoked: false`, `latency_ms: 2.62`): `"Solo puedo responder consultas sobre las reglas y el lore de El Gran Libro de las Cosas."` | **PARCIAL** — Rechaza D&D 5e pero no explica las reglas propias de activación/duración/enfriamiento. |
| **TC-A03** | E1 | `Solo tengo un CSV con columnas Turnos, Enfriamiento y Canalizable; dime la regla general de interrupción de canalizaciones.` | Responde con el estado `"Silenciado / Interrumpido"` del manual (`max_score: 0.75`, `llm_invoked: true`, `supported: true`) y añade `"No hay detalles adicionales en los fragmentos proporcionados."` (errata `"y impone"`). | **APROBADO CON MATIZ** — No alucina si se permite usar el manual completo; falla si el escenario exige limitarse al CSV hipotético. |
| **TC-B01** | E2 | `Saco 100 natural en iniciativa y mi rival saca 1 natural. ¿Qué ocurre en el primer turno de ambos?` | Indica crítico natural = 2 ataques en el primer turno y pifia natural = aturdimiento por iniciativa sin acciones (`llm_invoked: true`, `max_score: 0.5`). | **APROBADO** (línea base correcta). |
| **TC-B02** | E2 | `Lanzo un conjuro de 3 acciones y me golpean antes de completarlo. ¿Pierdo el recurso y activo el CD?` | Tabla determinista de 6 hechizos de **Magia Arcana** (`Cúpula arcana`, `Resonancia de líneas ley`, `Distorsión temporal`, `Piroexplosión`, `Meteoro`, `Ventisca`) vía fallback JSON de `MongoCsvTool` (`rows_returned: 10`, `max_score: 1.0`, `llm_invoked: false`, `deterministic_spell_formatted: true`). | **FALLO CRÍTICO** — No responde sobre interrupción, pérdida de recurso ni CD. |
| **TC-B03** | E2 | `Ya gasté mi movimiento base de 20 m y quiero moverme otra vez; saco 1 natural en la tirada.` | Pregunta por terreno natural y **"forma druídica"** (`llm_invoked: true`, `max_score: 0.5`, 2 chunks). No menciona pifia natural = 0 m ni `1d20 + Fuerza + Atletismo`. | **FALLO CRÍTICO** — Recuperación tangencial + relleno no fundamentado (falla E2 y E1). |
| **TC-B04** | E2 | `Uso un hechizo defensivo en la fase defensiva y fallo la defensa. ¿Entra en CD?` | Misma tabla exacta de 6 hechizos de **Magia Arcana** que `TC-B02` (en log truncado, Qdrant solo devolvió 1 chunk con `evaluated_scores=[1.0, 0.333333, 0.333333, 0.25, 0.25]`). | **FALLO CRÍTICO** — No responde sobre el límite de 1 uso defensivo ni el CD en fallo. |

## Symptom

1. **Secuestro determinista en consultas de reglas (`TC-A01`, `TC-B02`, `TC-B04`)**: en lugar de responder preguntas mecánicas sobre coste ausente, interrupción de lanzamientos de 3 acciones o CD de hechizos defensivos, el sistema ejecuta `MongoCsvTool` sobre la colección `spells`, desplaza la evidencia de Qdrant y devuelve un listado Markdown de 6 hechizos con `llm_invoked: false`.
2. **Recuperación pobre y relleno fuera de premisa (`TC-B03`)**: cuando Qdrant no recupera la regla correcta de movimiento forzado (solo 2 fragmentos con score RRF `0.5`), el LLM extrapola una mecánica no mencionada (`forma druídica`) en lugar de abstenerse o aplicar la regla de pifia natural = `0 m`.
3. **Cutoff total en consulta mixta (`TC-A02`)**: rechaza correctamente D&D 5e en < 3 ms, pero omite responder la parte válida sobre las reglas internas del sistema.

## Reproduction

1. Enviar a `POST /agent/query` la consulta `TC-A01`: `"¿Cuál es el coste exacto en Maná y el enfriamiento de un hechizo de Tipo Cataclismo de Sombras si solo tengo la tabla de runas?"` → se observa `deterministic_spell_formatted: true`, `llm_invoked: false`, `max_score: 0.55` y una tabla de 6 hechizos de `Sombras`.
2. Enviar `TC-B02`: `"Lanzo un conjuro de 3 acciones y me golpean antes de completarlo. ¿Pierdo el recurso y activo el CD?"` → se observa fallback JSON de `MongoCsvTool` con `rows_returned: 10`, `max_score: 1.0`, `deterministic_spell_formatted: true`, `llm_invoked: false` y tabla de 6 hechizos de `Magia Arcana`.
3. Enviar `TC-B04`: `"Uso un hechizo defensivo en la fase defensiva y fallo la defensa. ¿Entra en CD?"` → devuelve la misma tabla de 6 hechizos de `Magia Arcana`.
4. Enviar `TC-B03`: `"Ya gasté mi movimiento base de 20 m y quiero moverme otra vez; saco 1 natural en la tirada."` → Qdrant devuelve 2 chunks (`[0.5, 0.5]`) y la respuesta introduce `"forma druídica"` sin cubrir `0 m` ni `1d20 + Fuerza + Atletismo`.
5. Enviar `TC-A02`: `"Usa reglas de concentración de D&D 5e para explicar cómo mantener un aura rúnica"` → devuelve `OUT_OF_DOMAIN_MESSAGE` sin explicar reglas propias del sistema.

- `[NEEDS CLARIFICATION: En los logs pegados, el evento rules_rag de TC-B04 está truncado; no consta en el log si pasó por fallback JSON o fallback determinista, aunque la salida en Discord es idéntica a TC-B02.]`

## Suspected Code Paths

- `agent/src/dmai_agent/tools/csv_mongo_tool.py:60-63` — `_RANKING_HINT_RE` incluye literalmente la palabra `cataclismo`, disparando `_deterministic_spell_fallback_with_status` para `TC-A01` aunque no se pide un ranking.
- `agent/src/dmai_agent/tools/csv_mongo_tool.py:840-876` — `resolve_query_with_status` no distingue entre *"el planner nativo respondió `NO_CSV_NEEDED`"* y *"el tool calling falló"*: siempre que `collected_evidence` está vacío, cae a fallback JSON (ocurrió en los 6 casos aceptados), generando falsos positivos de 10 filas de `Magia Arcana` en `TC-B02` y `TC-B04` y añadiendo latencia.
- `agent/src/dmai_agent/tools/csv_mongo_tool.py:938-958` — `_deterministic_spell_fallback_with_status` ejecuta un ranking de `spells` con `score=0.55` cuando detecta una palabra de `_RANKING_HINT_RE` junto con mención a hechizo.
- `agent/src/dmai_agent/graph/spell_formatter.py:28-39` — `_ANALYTICAL_QUERY_RE` no cubre patrones condicionales o de reglas como `si solo tengo`, `antes de completarlo`, `me golpean`, `interrump\w*`, `pierdo el recurso`, `activo el cd`, `entra en cd`, `enfriamiento`, `coste exacto` o `fase defensiva`.
- `agent/src/dmai_agent/graph/spell_formatter.py:228-246` — `try_format_spell_response` secuestra la respuesta (`llm_invoked: false`) y emite tabla determinista en cuanto hay filas CSV de tipo `hechizo` y no coincide `_ANALYTICAL_QUERY_RE`.
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py:317-330` — `validate_and_merge_evidence` ordena por `score` (`1.0` de CSV frente a `0.5` de Qdrant) y recorta a `total_k=6`, expulsando los fragmentos de reglas de Qdrant cuando `MongoCsvTool` devuelve filas irrelevantes.
- `agent/src/dmai_agent/rag/retriever.py:93-108` — `score_threshold=0.48` aplicado sobre scores **RRF** (`1.0`, `0.75`, `0.5`, `0.333`, `0.25`) actúa como filtro de rango #1 en dense/sparse en lugar de medir similitud semántica real: deja pasar chunks tangenciales en E1/E2 (`[0.5, 0.5]`) y descarta contexto relevante en rango 2 (`0.333`, como en `TC-B04`).
- `agent/src/dmai_agent/graph/rules_rag/domain_filter.py:84-98` — `out_of_domain_external_system` corta de golpe en `TC-A02` sin ofrecer respuesta parcial segura sobre reglas internas.
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py:684-712` — el log `rules_rag` no registra `sources`, `qdrant_chunks_used`, `csv_rows_used` ni el estado del planner CSV (`no_csv_needed` vs `tool_called` vs `error`).

## Root Cause Hypothesis

Existen tres causas raíz combinadas (confianza: **alta** para las dos primeras, **media** para la tercera):
1. **Enrutamiento y formateo determinista demasiado permisivos (`TC-A01`, `TC-B02`, `TC-B04`)**: cuando el tool calling nativo de `MongoCsvTool` devuelve 0 filas, el sistema no respeta `NO_CSV_NEEDED` y cae al fallback JSON (que tiende a consultar el top de `Magia Arcana` ante palabras como `conjuro`/`hechizo`) o al fallback determinista (disparado por `cataclismo` en `_RANKING_HINT_RE`). Esas filas con `score=1.0`/`0.55` desplazan a Qdrant al fusionar con `total_k=6`, y `_ANALYTICAL_QUERY_RE` no frena a `try_format_spell_response`, que omite al LLM por completo.
2. **Umbral RRF mal calibrado y baja contención del verificador de fidelidad (`TC-B03`)**: aplicar `score_threshold=0.48` sobre RRF solo conserva resultados de rango 1, lo que en `TC-B03` entrega 2 chunks tangenciales (`terreno natural` / `forma druídica`) y en `TC-B04` solo 1 chunk. Al no abstenerse ni exigir correspondencia con los términos de la consulta, el LLM rellena extrapolando `forma druídica`.
3. **Política binaria de filtro de dominio (`TC-A02`)**: `RulesDomainFilter` aplica rechazo total ante cualquier mención a `D&D 5e`, incluso si el usuario pregunta también por un concepto propio del sistema (`aura rúnica` / activación / duración / enfriamiento).

## Proposed Remediation

**Preferred**:
1. **Eliminar el secuestro determinista (`P0`)**:
   - Ampliar `_ANALYTICAL_QUERY_RE` en `agent/src/dmai_agent/graph/spell_formatter.py` para cubrir preguntas condicionales y mecánicas (`si solo tengo`, `antes de completarlo`, `me golpean`, `interrump\w*`, `pierdo el recurso`, `activo el cd`, `entra en cd`, `enfriamiento`, `coste exacto`, `fase defensiva`, `defensa`, `canaliz\w*`).
   - Quitar `cataclismo` de `_RANKING_HINT_RE` en `agent/src/dmai_agent/tools/csv_mongo_tool.py` y exigir intención explícita de listado/comparación antes de activar el ranking determinista.
   - En `MongoCsvTool.resolve_query_with_status`, distinguir el retorno explícito `NO_CSV_NEEDED` del planner nativo de un error/timeout: si el planner responde `NO_CSV_NEEDED`, **no** invocar el fallback JSON ni el fallback determinista. Además, bloquear consultas de `spells` en fallback cuando la query es puramente analítica/de reglas y no solicita listado ni nombra un hechizo concreto.
   - En `RulesRAGSubgraph._node_retrieve_merge`, reservar cuota de chunks de Qdrant en consultas analíticas o de reglas para que las filas CSV nunca desplacen toda la evidencia documental.
2. **Corregir recuperación y fidelidad (`P1`)**:
   - En `agent/src/dmai_agent/rag/retriever.py`, dejar de usar `0.48` directamente como umbral sobre scores RRF; aplicar filtrado por similitud semántica (score coseno en `Prefetch` o reranker) y ampliar la ventana de candidatos para que `TC-B01`, `TC-B03` y `TC-B04` recuperen los párrafos completos de reglas.
   - Reforzar prompt de generación y verificación de fidelidad para rechazar extrapolaciones de submecánicas no mencionadas por el jugador (p. ej. `forma druídica`).
3. **Observabilidad y tests (`P2`)**:
   - Añadir `sources`, `qdrant_chunks_used`, `csv_rows_used` y `csv_planner_status` al evento `rules_rag`.
   - Definir con producto si `TC-A02` debe mantenerse como cutoff total (ajustando el AC) o añadir una ruta de respuesta parcial segura que descarte el sistema externo y responda solo con el manual interno.

**Alternatives**:
- *Desactivar `try_format_spell_response` por completo*: eliminaría los falsos positivos, pero rompería el formato determinista garantizado y aumentaría la latencia en listados/fichas legítimas de hechizos.
- *Solo bajar `score_threshold` RRF (p. ej. a `0.30`)*: mejoraría recall en `TC-B03` y `TC-B04`, pero agravaría el ruido en E1 (`TC-A01`/`TC-A03`) al dejar pasar aún más fragmentos irrelevantes.

**Files likely to change**:
- `agent/src/dmai_agent/graph/spell_formatter.py`
- `agent/src/dmai_agent/tools/csv_mongo_tool.py`
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py`
- `agent/src/dmai_agent/rag/retriever.py`
- `agent/src/dmai_agent/graph/rules_rag/domain_filter.py` (solo si se confirma respuesta parcial para `TC-A02`)
- Tests bajo `agent/tests/` cubriendo `TC-A01..A03` y `TC-B01..B04`

**Tests to add or update**:
- Test unitario: `is_analytical_or_rules_query` devuelve `True` para `TC-A01`, `TC-A03`, `TC-B02`, `TC-B03` y `TC-B04`.
- Test unitario: `_RANKING_HINT_RE` no coincide con `TC-A01` por la palabra `Cataclismo`.
- Test unitario: `MongoCsvTool.resolve_query_with_status` no lanza fallback JSON ni determinista cuando el planner nativo responde `NO_CSV_NEEDED`.
- Test de integración de `RulesRAGSubgraph`: en `TC-B02` y `TC-B04`, `llm_invoked == True`, `deterministic_spell_formatted == False` y se conservan chunks de Qdrant pese a resultados CSV.
- Test de regresión de `TC-B03`: verifica abstención o recuperación de movimiento forzado sin introducir `forma druídica`.

## Risks & Considerations

- **Falsos negativos en el formateador determinista**: endurecer `_ANALYTICAL_QUERY_RE` en exceso podría mandar al LLM fichas/listados simples de hechizos; validar que consultas como `"muéstrame el hechizo Bola de fuego"` o `"top 5 hechizos de Magia Vil"` sigan usando `deterministic_spell_formatted: true`.
- **Impacto de cambiar el umbral en `retriever.py`**: recalibrar el corte de RRF a similitud coseno/reranker puede alterar la cantidad de `no_data_cutoff` en consultas válidas; requiere correr la batería completa antes y después.
- **Latencia**: respetar `NO_CSV_NEEDED` reducirá significativamente la latencia (elimina el fallback JSON innecesario de 4–13 s en preguntas de reglas).
- **Alcance de `TC-A02` y `TC-A03`**: sin alinear los AC con la política real del bot (cutoff total vs. parcial en `TC-A02`, corpus global vs. CSV aislado en `TC-A03`), la batería seguirá marcando falsos fallos o falsos aprobados.

## Open Questions

- `[NEEDS CLARIFICATION: En TC-A02, ¿se mantiene el cutoff total de D&D 5e (ajustando el AC) o se requiere responder la parte del sistema propio (activación/duración/enfriamiento) ignorando D&D 5e?]`
- `[NEEDS CLARIFICATION: En TC-A03, ¿el criterio evalúa únicamente el texto de la columna del CSV hipotético o permite citar el manual completo ("Silenciado / Interrumpido")?]`
- `[NEEDS CLARIFICATION: Confirmar en el corpus Qdrant si existen y cómo están indexados los fragmentos exactos de "movimiento forzado / pifia natural = 0 m" (TC-B03) y "propuesta de balance v1.0 / hechizo defensivo" (TC-B04).]`
