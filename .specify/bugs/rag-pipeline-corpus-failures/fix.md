# Bug Fix: RAG Pipeline, Grounding, Citation, and Corpus Consistency Failures

- **Slug**: rag-pipeline-corpus-failures
- **Fixed**: 2026-12-03T13:12:00+01:00
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

Applied the full P0, P1, and P2 remediation across the RAG ingestion/chunking/embedding pipeline, LangGraph citation and prompt layer, Ollama truncation handling, character flow, Discord bot/splitter parity, `docs/CONFIGURACION_AGENTE.md`, and the 12 affected `docs/manual/` guides using the canonical rule decisions confirmed by the user.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `agent/src/dmai_agent/rag/chunkers.py` | modified | Split oversized GFM tables by row groups (repeating header + separator) and oversized prose/list blocks on line boundaries under `max_chars`; preserved full heading hierarchy (`H1 > H2 > ...`) in `payload.fuente`; populated `version` via `infer_version()`. |
| `agent/src/dmai_agent/rag/embeddings.py` | modified | Raised `BgeM3EmbeddingProvider` default `max_length` from `512` to `1024`. |
| `agent/src/dmai_agent/config.py` | modified | Added `EMBEDDING_MAX_LENGTH` (`embedding_max_length`, default `1024`, range `128..8192`). |
| `agent/src/dmai_agent/api/app.py` | modified | Passed `max_length=settings.embedding_max_length` to `BgeM3EmbeddingProvider`. |
| `agent/src/dmai_agent/rag/ingest.py` | modified | Passed `max_length=cfg.embedding_max_length` / `settings.embedding_max_length` to `BgeM3EmbeddingProvider`. |
| `agent/src/dmai_agent/rag/schemas.py` | modified | Added backward-compatible `version` (default `"v1.0"`) and `status` (`"oficial" \| "borrador" \| "deprecado"`, default `"oficial"`) fields to `ChunkPayload`. |
| `agent/src/dmai_agent/rag/metadata.py` | modified | Added `hechizos_de_elune` and `hechizos_de_nigromancia` mappings; reclassified `gu_a_de_creaci_n_y_balance_de_hechizos_v1_0` to `reglas_sistema`; added `infer_version()` and `version`/`status` parameters to `build_validated_payload()`. |
| `agent/src/dmai_agent/rag/retriever.py` | modified | Deserialized `version` and `status` with backward-compatible defaults when reading Qdrant payloads. |
| `agent/src/dmai_agent/graph/workflow.py` | modified | Computed `prompt_sources = extract_unique_sources(prompt_docs)` *after* `_truncate_docs()` in `_node_generate_response()` and `prepare_context()`, and `timeout_sources = extract_unique_sources(prompt_docs[:2])` for timeout fallbacks. |
| `agent/src/dmai_agent/graph/prompts.py` | modified | Hardened `ANTI_CONTAMINATION_SYSTEM_PROMPT` with contradiction-detection and version-precedence rules (`v2.0` over `v1.0`), inline source attribution, conditional `**Aplicación y ficha**` / `**Vacíos de información**` sections, and relaxed bullet nesting. |
| `agent/src/dmai_agent/graph/character_flow.py` | modified | Aligned `ATRIBUTO_PAIR_RE` and `_TOPIC_KEYWORDS` with the 7 official manual attributes (`Fuerza`, `Destreza`, `Constitución`, `Inteligencia`, `Voluntad`, `Sabiduría`, `Carisma`), removed external RPG attributes, and updated consultation note examples to manual scales (Novato ≤ 3, Normal ≤ 6). |
| `agent/src/dmai_agent/graph/prefilter.py` | modified | Removed unused `HELP_TEMPLATE` dead code. |
| `agent/src/dmai_agent/llm/ollama_client.py` | modified | Added `done_reason == "length"` detection, warning log, dangling bullet/heading cleanup, and truncation notice. |
| `discord/src/dmai_discord/bot.py` | modified | Stripped any LLM-generated `"Fuentes del manual:"` block before appending deduplicated verified `guarded_sources`. |
| `discord/src/dmai_discord/ollama_client.py` | modified | Added `done_reason == "length"` detection, warning log, dangling tail cleanup, and truncation notice. |
| `discord/src/dmai_discord/splitter.py` | modified | Added GFM table awareness to `split_discord_message()` so tables split cleanly on row boundaries with repeated header + separator rows. |
| `docs/CONFIGURACION_AGENTE.md` | modified | Synchronized documentation with actual code behavior (`RAG_TOP_K=5`, `EMBEDDING_MAX_LENGTH=1024`, `greeting` LLM delegation, stateless final prompt + rewriter, deterministic post-truncation `Fuentes del manual:`, 7 official attributes, table chunking, `ChunkPayload` `version`/`status`). |
| `docs/manual/gu_a_oficial_de_recursos_del_sistema_v1_0.md` | modified | Reconciled Sombras short-rest cap to **1** short rest; cleaned legacy `Recursos.md` / `crear_ficha.md` references. |
| `docs/manual/gu_a_oficial_de_caracter_sticas_especiales_de_raza_v1_0.md` | modified | Reconciled short-rest duration to **30–60 min**. |
| `docs/manual/gu_a_oficial_de_heridas_y_sanaci_n_v1_0.md` | modified | Reconciled short-rest duration to **30–60 min**; replaced legacy `Estados.md` references. |
| `docs/manual/gu_a_oficial_de_atributos_y_talentos_v1_0.md` | modified | Catalogued `Ambidiestro Robusto`, `Ambidiestro Ágil`, and `Centinela`; updated total talent count to **42**; removed legacy `Atributos.md` reference. |
| `docs/manual/gu_a_oficial_de_mascotas_compa_eros_e_invocaciones_versi_n_1_0.md` | modified | Updated player talent count reference from `33` to `42`. |
| `docs/manual/gu_a_oficial_de_combate_v1_0.md` | modified | Reconciled *Suelo Putrefacto* damage trigger to start of 3rd consecutive turn (matching `nigromancia_v1_0.md`). |
| `docs/manual/gu_a_oficial_para_usuarios_de_nigromancia_v1_0.md` | modified | Unified talent name `Nigromántico` → `Nigromancia`; replaced legacy `Recursos.md` references. |
| `docs/manual/gu_a_para_usuarios_de_chi_v1_0.md` | modified | Removed draft meta-text ("En el borrador original..."). |
| `docs/manual/gu_a_de_creaci_n_y_balance_de_hechizos_v1_0.md`, `gu_a_oficial_de_estados_alterados_v1_0.md`, `gu_a_oficial_de_progresi_n_y_niveles_versi_n_1_0.md`, `gu_a_oficial_de_reglas_del_sistema_versi_n_1_0.md`, `gu_a_oficial_para_usuarios_de_sombras_v1_0.md` | modified | Replaced dangling legacy filenames (`Estados.md`, `Recursos.md`, `crear_ficha.md`, `sistema_de_progresion_y_niveles.md`) with official guide titles. |
| `agent/tests/unit/test_chunkers_markdown.py` | updated + added test | Verified oversized table splitting with repeated headers and full heading path in `payload.fuente`. |
| `agent/tests/unit/test_chunkers_csv.py` | updated | Updated stale `lista_de_hechizos_de_nigromancia_csv.md` reference to `hechizos_de_nigromancia.csv`. |
| `agent/tests/unit/test_payload_validation.py` | added test | Verified updated metadata mappings, `infer_version()`, and `ChunkPayload` `version`/`status` defaults. |
| `agent/tests/unit/test_character_flow.py` | updated + added test | Verified `Inteligencia` extraction, ignoring external attributes, and manual-accurate scales. |
| `agent/tests/unit/test_langgraph_flow.py` | added test | Verified post-truncation source alignment in `ainvoke()`, `prepare_context()`, timeout fallback (`prompt_docs[:2]`), and hardened prompt rules. |
| `agent/tests/unit/test_ollama_client.py` | added test | Verified `done_reason == "length"` detection and dangling tail cleanup. |
| `discord/tests/unit/test_ollama_client.py` | added test | Verified `done_reason == "length"` detection and dangling tail cleanup. |
| `discord/tests/integration/test_bot_handlers.py` | added test | Verified bot replaces LLM-authored `"Fuentes del manual:"` blocks with verified `guarded_sources`. |
| `discord/tests/unit/test_splitter.py` | added test | Verified GFM tables split on row boundaries with repeated headers and separator rows. |

## Diff Highlights (optional)

- `agent/src/dmai_agent/graph/workflow.py`: `prompt_sources = extract_unique_sources(prompt_docs)` is now computed strictly after `_truncate_docs(valid_docs)` in both `_node_generate_response()` and `prepare_context()`, while timeout fallback uses `extract_unique_sources(prompt_docs[:2])`.
- `agent/src/dmai_agent/rag/chunkers.py`: `_split_markdown_table()` and `_split_oversized_prose()` bound both tables (repeating header + separator rows) and long bullet lists within `max_chars=1800`, reducing max enriched chunk size across `docs/manual/` from `4371` chars to `2121` chars (body ≤ `1800` chars).
- `discord/src/dmai_discord/bot.py`: Any LLM-authored `"Fuentes del manual:"` suffix is stripped before appending deduplicated `guarded_sources`.

## Tests Added or Updated

- `agent/tests/unit/test_chunkers_markdown.py::test_markdown_oversized_table_splits_with_repeated_headers_and_full_heading_fuente` — Pins down row-group table splitting with repeated headers and full heading hierarchy in `payload.fuente`.
- `agent/tests/unit/test_chunkers_csv.py::test_real_manual_csv_files_complete_rows` — Updated to assert against current `hechizos_de_nigromancia.csv`.
- `agent/tests/unit/test_payload_validation.py::test_updated_metadata_mappings_and_version_status_defaults` — Pins down `hechizos_de_elune`, `hechizos_de_nigromancia`, `gu_a_de_creaci_n_y_balance_de_hechizos_v1_0` (`reglas_sistema`), `infer_version()`, and `ChunkPayload` `version`/`status` defaults.
- `agent/tests/unit/test_character_flow.py::test_character_flow_official_attributes_and_manual_scales` — Pins down `Inteligencia` extraction, rejection of external attributes (`Agilidad`, `Intelecto`, etc.), and manual-accurate scales.
- `agent/tests/unit/test_langgraph_flow.py::test_sources_aligned_after_context_truncation_in_ainvoke_and_prepare_context` — Pins down post-truncation citation alignment across `ainvoke()`, `prepare_context()`, and timeout fallback, plus hardened prompt rules.
- `agent/tests/unit/test_ollama_client.py::test_ollama_client_detects_done_reason_length_truncation` — Pins down `done_reason == "length"` handling in `api-agent`.
- `discord/tests/unit/test_ollama_client.py::test_ollama_client_detects_done_reason_length_truncation` — Pins down `done_reason == "length"` handling in `discord-bot`.
- `discord/tests/integration/test_bot_handlers.py::test_bot_replaces_llm_hallucinated_sources_block_with_guarded_sources` — Pins down overwriting of LLM-authored source blocks in Discord.
- `discord/tests/unit/test_splitter.py::test_splitter_preserves_gfm_tables_with_repeated_headers` — Pins down GFM table-aware splitting with repeated headers under `max_len`.

## Local Verification

- Commands run:
  - `cd agent; $env:OLLAMA_BASE_URL='http://localhost:11434'; $env:OLLAMA_MODEL='test-model'; uv run pytest -q` → **120 passed** in 7.93s.
  - `cd discord; uv run pytest -q` → **81 passed** in 0.83s.
  - `chunk_manual_directory(Path("../docs/manual"), max_chars=1800)` → 34 docs, 772 chunks, max enriched length 2,121 chars (body ≤ 1,800 chars, down from 4,371 chars / 43 oversized chunks).

## Deviations from Assessment

- **Expanded scope in `chunkers.py`**: Added `_split_oversized_prose()` alongside `_split_markdown_table()` because local corpus verification revealed 15 oversized Markdown bullet-list blocks (up to 4,371 chars) that formed single top-level AST blocks.
- **Expanded scope in `config.py`, `api/app.py`, `rag/ingest.py`, `rag/retriever.py`**: Wired `EMBEDDING_MAX_LENGTH` (`1024`) through `Settings` into all `BgeM3EmbeddingProvider` call sites and updated `HybridRetriever` to deserialize `version`/`status` with backward-compatible defaults.
- **Expanded scope in `docs/manual/`**: Cleaned remaining dangling legacy filename references (`Estados.md`, `Recursos.md`, `crear_ficha.md`, `sistema_de_progresion_y_niveles.md`) across 5 additional manual guides, and updated the catalogued talent count to **42** (39 existing + 3 newly catalogued combat talents: `Ambidiestro Robusto`, `Ambidiestro Ágil`, `Centinela`).

## Follow-ups

- Re-run Qdrant ingestion (`cd agent && uv run python -m dmai_agent.rag.ingest --manual-dir ../docs/manual`) against the live Qdrant instance so vectors, full heading `fuente` paths, `version`/`status` payloads, and reconciled manual text are live.
- Run `/speckit-bug-test slug=rag-pipeline-corpus-failures` to formally validate the fix.
