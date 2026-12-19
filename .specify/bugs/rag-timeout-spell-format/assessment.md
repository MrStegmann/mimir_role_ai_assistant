# Bug Assessment: Timeouts en inferencia, contaminación de hechizos y hardening de api-agent

- **Slug**: rag-timeout-spell-format
- **Created**: 2026-12-17
- **Source**: pasted text (Plan de Cambios y Corrección de Fallos — DMAI, 17 de diciembre de 2026)
- **Verdict**: valid
- **Severity**: critical

## Report (verbatim or summarized)

Informe de calibración sobre el entorno en marcha (`rol-qwen3:latest`, 8.2B `Q3_K_M`, `num_ctx=8192`) con 5 fallos confirmados:

- **F-01 (Crítica)**: Alta tasa de `inference_timeout` (4 de 8 intentos fallidos) en `subgraph.py` a los `73.5s`–`104.5s`, frente a respuestas exitosas de `35.3s`–`66.5s`.
- **F-02 (Crítica)**: Contaminación y rama errónea en consultas de 1 hechizo (`Bola de fuego`): `MongoCsvTool` devolvió 1 fila exacta (`arcane_spells`), pero `subgraph.py` la fusionó con 5 chunks de Qdrant (`merged_count: 6`, `llm_invoked: false`) y emitió una tabla de lista con 4 filas `"No especificado en el manual"`.
- **F-03 (Alta)**: `OllamaLLMClient.generate()` no soporta control dinámico completo de `options` por tipo de nodo (`num_predict`, `repeat_penalty`, `think`). *(Nota de auditoría de código: parte de esto ya existe en `ollama_client.py`, pero falta aplicarlo en `generation.py` y revisar perfiles).*
- **F-04 (Media)**: Rigidez de tono, matices mecánicos añadidos no explícitos (ej. *Iniciativa 100 natural*) y mensajes de corte estáticos en `rules_rag`.
- **F-05 (Baja)**: Ruido de red / escaneos HTTP (`WARNING: Invalid HTTP request received`, `GET / HTTP/1.1 404 Not Found` desde `91.231.89.97`) en el puerto expuesto de `api-agent`.

## Symptom

1. Las consultas al subgrafo `rules_rag` sufren `inference_timeout` frecuentes (~50% en la batería de calibración) al superar los presupuestos de timeout configurados frente a la latencia real del modelo `rol-qwen3:latest`.
2. Las consultas de un hechizo concreto (p. ej. `Bola de fuego`) recuperan la fila exacta de MongoDB CSV, pero al mezclarse con chunks narrativos de Qdrant se desvían a la plantilla de lista de varios hechizos y muestran filas `"No especificado en el manual"`.
3. `api-agent` expone el puerto `8000` en todas las interfaces (`0.0.0.0:8000`), recibiendo tráfico HTTP no autorizado de escáneres externos.

## Reproduction

1. Enviar consultas de reglas al endpoint de `api-agent` / `rules_rag` con `rol-qwen3:latest` en el entorno de producción actual; observar `error_code: "inference_timeout"` entre `73.5s` y `104.5s`.
2. Consultar `"Explícame el hechizo Bola de fuego con todos sus datos y reglas"` cuando Qdrant devuelve chunks con `tipo == "hechizo"` que contienen `|` y `:`; observar `merged_count: 6` y renderizado en tabla de lista con filas `"No especificado en el manual"`.
3. Revisar logs de `api-agent` expuesto en `docker-compose.yml` (`8000:8000`) para observar peticiones `GET / HTTP/1.1 404` desde IPs externas.

## Suspected Code Paths

- `agent/src/dmai_agent/graph/rules_rag/subgraph.py:187-223` (`_node_retrieve_merge`) — Fusiona incondicionalmente `csv_items` con `bundle.items` de Qdrant hasta `merged_cap`, incluso cuando `csv_items` devuelve 1 coincidencia exacta de hechizo.
- `agent/src/dmai_agent/graph/spell_formatter.py:128-141` (`try_format_spell_response`) — Identifica documentos de hechizo comprobando solo `d.payload.tipo == "hechizo" and "|" in d.text and ":" in d.text`, lo que permite que chunks narrativos/tabulares de Qdrant pasen el filtro y disparen `format_spell_list` con campos `"No especificado en el manual"`.
- `agent/src/dmai_agent/tools/csv_mongo_tool.py:124-129` (`build_csv_row_search_result`) — Asigna `chunk_id` con prefijo `mongodb_csv_...`, señal fiable para distinguir registros CSV reales de chunks de Qdrant.
- `agent/src/dmai_agent/llm/ollama_client.py:22-58,152-186,397-430` — **Ya soporta** `options` (`num_predict`, `repeat_penalty`, `top_k`, `top_p`, `num_ctx`), `think` y preservación en `DeterministicLLMClient` (F-03 está parcialmente resuelto en el cliente).
- `agent/src/dmai_agent/graph/rules_rag/generation.py:86-94` (`generate_draft`) — Pasa `temperature=0.25` y `options={"repeat_penalty": 1.1, "top_k": 40, "top_p": 0.9}`, pero **no fija `think=False` ni `num_predict` acotado** (p. ej. `768–1024`).
- `agent/src/dmai_agent/config.py:201-224` y `.env:25,34` — Presupuestos ajustados (`rules_rag_rewrite_timeout_seconds=8.0`, `rules_rag_verify_timeout_seconds=20.0`, `LLM_GENERATION_TIMEOUT_SECONDS=90`) frente a latencias reales de `35s–66s` por llamada y múltiples llamadas encadenadas (`csv_tool` + `generate_draft` + `verify_fidelity`).
- `agent/src/dmai_agent/graph/rules_rag/prompts.py:30-39` (`GENERATION_SYSTEM_PROMPT`) — Ya incluye tono cercano, pero no refuerza explícitamente el uso de tablas Markdown para comparativas/escalas ni prohíbe extrapolaciones mecánicas sutiles.
- `docker-compose.yml:39-40` — Publica `"8000:8000"` en `0.0.0.0` sin restricción a `127.0.0.1` o red interna.

## Root Cause Hypothesis

1. **F-02**: `_node_retrieve_merge` mezcla resultados exactos de `MongoCsvTool` con chunks de Qdrant, y `try_format_spell_response` no distingue el origen real de los documentos (`mongodb_csv_` vs Qdrant), provocando que chunks de Qdrant con `|` y `:` contaminen la lista de hechizos y desvíen una consulta de 1 hechizo hacia `format_spell_list`. (Confianza: **high**).
2. **F-01 / F-03**: Aunque `OllamaLLMClient` y `DeterministicLLMClient` ya soportan `think` y `options`, `generate_draft` no acota `num_predict` ni fuerza `think=False`, y el grafo ejecuta llamadas secuenciales al LLM (`csv_tool`, `generate_draft`, `verify_fidelity`, `regenerate_once`) con timeouts de `8s`/`20s`/`90s` que superan la capacidad del hardware actual. (Confianza: **high**).
3. **F-04 / F-05**: Falta ajuste fino en `GENERATION_SYSTEM_PROMPT` para evitar extrapolaciones mecánicas y exposición abierta del puerto `8000` en `docker-compose.yml`. (Confianza: **high**).

## Proposed Remediation

**Preferred**:
1. **Aislar hechizos exactos de `MongoCsvTool` (F-02)**:
   - En `spell_formatter.py`, restringir `spell_docs` a resultados provenientes de CSV estructurado (p. ej. verificando `chunk_id.startswith("mongodb_csv_")` o un marcador/campo válido de nombre de hechizo proveniente de colecciones de hechizos), excluyendo chunks narrativos de Qdrant.
   - En `subgraph.py` (`_node_retrieve_merge`), cuando `csv_items` devuelva exactamente 1 hechizo y la consulta no sea de listado (`_SPELL_LIST_HINT_RE`), no mezclar con `qdrant_tail` (o priorizar directamente el formateo determinista de 1 hechizo).
2. **Perfiles de generación y timeouts realistas (F-01 / F-03)**:
   - En `generation.py` (`generate_draft`), pasar explícitamente `think=False` (o configurable) y `num_predict` acotado (`768–1024`) con `repeat_penalty=1.05–1.10`.
   - En `config.py` / `.env`, alinear `rules_rag_verify_timeout_seconds`, `rules_rag_rewrite_timeout_seconds` y `LLM_GENERATION_TIMEOUT_SECONDS` con la latencia real medida, y evaluar omitir o aligerar pasos redundantes cuando haya evidencia fuerte.
3. **Prompt y red (F-04 / F-05)**:
   - Reforzar en `prompts.py` el uso de tablas Markdown en comparativas/escalas y la prohibición de extrapolar ventajas mecánicas no explícitas.
   - En `docker-compose.yml`, restringir `api-agent` a `127.0.0.1:8000:8000` (o red interna Docker si `backoffice-web` no requiere acceso directo desde el navegador del host).

**Alternatives** (optional):
- Desactivar `verify_fidelity` cuando `max_score >= 0.5` y `evidence_count` sea alto — reduce a la mitad la latencia por consulta, a cambio de depender solo del prompt de fidelidad en generación (trade-off con FR-014).

**Files likely to change**:
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py`
- `agent/src/dmai_agent/graph/spell_formatter.py`
- `agent/src/dmai_agent/graph/rules_rag/generation.py`
- `agent/src/dmai_agent/config.py`
- `agent/src/dmai_agent/graph/rules_rag/prompts.py`
- `docker-compose.yml`
- `.env.example` (y `.env` en despliegue)

**Tests to add or update**:
- `agent/tests/unit/test_rules_rag_subgraph.py` — Verificar que 1 fila exacta de `csv_tool` para un hechizo no se contamina con chunks de Qdrant y usa la plantilla de 1 hechizo.
- `agent/tests/unit/test_rules_rag_contracts.py` / nuevo test de `spell_formatter` — Verificar que chunks de Qdrant con `|` y `:` nunca pasan como filas de `format_spell_list`.
- `agent/tests/unit/test_ollama_client.py` / tests de `generation.py` — Verificar que `generate_draft` envía `num_predict` y `think=False` según perfil.

## Risks & Considerations

- **FR-014 / Fidelidad**: Si se omite `verify_fidelity` en rutas de alta confianza para ganar latencia, debe quedar explícitamente aprobado respecto a los requisitos de auditoría del proyecto.
- **Acceso a `api-agent` desde `backoffice-web`**: Antes de quitar el mapeo de puerto en `docker-compose.yml`, confirmar si el frontend de `backoffice-web` llama a `localhost:8000` desde el navegador o a través de proxy interno de Nginx.
- **Valores en `.env`**: Las claves/timeouts en `.env` local no se versionan; documentar los cambios recomendados en `.env.example`.

## Open Questions

- [NEEDS CLARIFICATION: ¿`backoffice-web` consume `api-agent` vía proxy interno de Nginx o directamente desde el navegador del usuario en `http://<host>:8000`?]
- [NEEDS CLARIFICATION: ¿Se permite omitir `verify_fidelity` cuando `max_score >= 0.5` o se prefiere mantenerlo ajustando `verify_timeout_seconds` y `num_predict`?]
