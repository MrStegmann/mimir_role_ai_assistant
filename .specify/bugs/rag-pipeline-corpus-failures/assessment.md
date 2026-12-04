# Bug Assessment: RAG Pipeline, Grounding, Citation, and Corpus Consistency Failures

- **Slug**: rag-pipeline-corpus-failures
- **Created**: 2026-12-03T12:59:00+01:00
- **Source**: `docs/REPORTE_ANALISIS_FALLOS_RAG.md` (local audit report provided as context)
- **Verdict**: valid
- **Severity**: critical

## Report (verbatim or summarized)

Static audit of the `DMAI` repository (`agent/`, `discord/`, `docs/manual/`, `docs/`) documented in `docs/REPORTE_ANALISIS_FALLOS_RAG.md` identified structural bugs across the RAG ingestion/retrieval pipeline, prompt/grounding layer, citation traceability, Discord rendering/output handling, and the 34-file manual corpus:

- **P0 (Critical) — Active contradictions in `docs/manual/` without conflict-detection rules in the prompt**:
  - Sombras short-rest cap: **2** short rests (`gu_a_oficial_de_recursos_del_sistema_v1_0.md:91,123,132`) vs **1** short rest (`gu_a_oficial_para_usuarios_de_sombras_v1_0.md:78`).
  - Short rest duration: **15–30 min** (`gu_a_oficial_de_caracter_sticas_especiales_de_raza_v1_0.md:69`, `gu_a_oficial_de_heridas_y_sanaci_n_v1_0.md:130`) vs **30–60 min** (`gu_a_oficial_de_recursos_del_sistema_v1_0.md:123`, `gu_a_oficial_de_reglas_del_sistema_versi_n_1_0.md:135`).
  - Total talent count: **33** (`gu_a_oficial_de_mascotas_compa_eros_e_invocaciones_versi_n_1_0.md:22`) vs **39** (`gu_a_oficial_de_atributos_y_talentos_v1_0.md:44-129`).
  - *Suelo Putrefacto* trigger/damage: after 2 turns (`gu_a_oficial_de_combate_v1_0.md:171`) vs start of 3rd consecutive turn (`gu_a_oficial_para_usuarios_de_nigromancia_v1_0.md:31`).
  - Talent naming mismatches (`Nigromancia` vs `Nigromántico`), uncatalogued talents (`Ambidiestro Ágil`, `Ambidiestro Robusto`, `Centinela`), draft meta-text (`gu_a_para_usuarios_de_chi_v1_0.md:107`), and dangling legacy file references (`Recursos.md`, `Atributos.md`, `Estados.md`).
- **P0 (Critical) — Silent embedding truncation and oversized unsplit chunks**:
  - `BgeM3EmbeddingProvider` defaults to `max_length=512`, silently truncating ~43 oversized chunks (>1800 chars, up to 4321 chars) produced because `_split_section_blocks()` never splits sections containing tables or fenced blocks. `_truncate_docs()` then hard-cuts chunks mid-text at `context_max_chars`.
- **P1 (High) — Citation misalignment and ambiguity**:
  - `sources` are extracted from `valid_docs` *before* `_truncate_docs()`, citing chunks the LLM never received (both in `ainvoke`/`_node_generate_response` and `prepare_context`).
  - `discord/src/dmai_discord/bot.py` skips replacing LLM-authored `"Fuentes del manual:"` blocks instead of enforcing verified `guarded_sources`.
  - `payload.fuente` only stores `section.heading_path[-1]`, losing parent heading hierarchy (`H1 > H2`).
- **P1 (High) — Rigid prompt template & weak grounding rules**:
  - `ANTI_CONTAMINATION_SYSTEM_PROMPT` mandates 4 fixed sections (including `**Vacíos de información**` and `**Aplicación y ficha**`) and forbids nested bullets, inducing artificial "missing information" claims, filler, and flattened rule hierarchies, while lacking explicit instructions for contradiction reporting, version precedence (`v2.0` vs `v1.0`), and inline source attribution.
- **P2 (Medium) — Code hygiene, output validation, metadata, Discord formatting, and doc drift**:
  - Neither Ollama client checks `done_reason == "length"` or validates post-generation structural completeness.
  - `character_flow.py` accepts external RPG attributes (`Agilidad`, `Intelecto`, `Espíritu`, `Aguante`, `Percepción`), omits official attribute `Inteligencia`, and injects D&D-like scale examples (`Fuerza 15, Intelecto 14`).
  - `metadata.py` maps stale doc IDs (`grimorio_de_hechizos_de_elune`, `lista_de_hechizos_de_nigromancia_csv`) instead of current files (`hechizos_de_elune.csv`, `hechizos_de_nigromancia.csv`), and misclassifies `gu_a_de_creaci_n_y_balance_de_hechizos_v1_0` as `magia_arcana`.
  - `ChunkPayload` lacks `version` / `status` metadata.
  - `discord/src/dmai_discord/splitter.py` splits Markdown tables mid-table when responses exceed 2000 chars.
  - `docs/CONFIGURACION_AGENTE.md` contradicts current code behavior (sources attachment, history injection, `HELP_TEMPLATE` dead code in `prefilter.py`).

## Symptom

Players querying rules or building character sheets via `api-agent` or Discord receive answers with false "information gaps", silent omissions of late-section balance rules/tables, unflagged contradictions between manual guides, citations pointing to chunks truncated before reaching the LLM (or hallucinated by the LLM in Discord), external D&D-style attribute prompts (`Intelecto 14`, `Agilidad 12`) that ignore `Inteligencia`, and broken Markdown tables or truncated outputs when hitting length limits.

## Reproduction

1. **Oversized chunk & embedding truncation**: Run `chunk_manual_directory(Path("docs/manual"), max_chars=1800)` and observe 43 chunks exceeding 1800 chars (up to 4321 chars in `gu_a_oficial_de_razas_y_linajes_v1_0.md` and 3540 chars in `gu_a_oficial_de_combate_v1_0.md`). Pass those chunks to `BgeM3EmbeddingProvider._encode_batch()` with `max_length=512` — tokens beyond 512 are silently dropped from both dense and sparse vectors.
2. **Pre-truncation citation leak**: Configure `AgentWorkflow(..., context_max_chars=1500)` with 5 retrieved `valid_docs` totaling >4000 chars. Execute `ainvoke()` or `prepare_context()`. Observe `result["sources"]` (and the appended `Fuentes del manual:` block) lists all 5 chunks even though `_truncate_docs()` only passed the first 1–2 chunks into `user_prompt`.
3. **Discord LLM citation bypass**: In `DMAIDiscordBot._dispatch_authorized_query()`, have Ollama return a response already containing `"Fuentes del manual:\n- Invented Source"`. Because line 376 checks `"Fuentes del manual:" not in response_text`, the bot preserves the LLM's unverified block instead of replacing it with `guarded_sources`.
4. **Corpus contradictions**: Query the agent for *"¿Cuántos descansos cortos puede hacer un usuario de Sombras y cuánto dura un descanso corto?"* or *"¿Cuándo empieza a hacer daño el Suelo Putrefacto?"*. Conflicting chunks exist in `docs/manual/` and `ANTI_CONTAMINATION_SYSTEM_PROMPT` has no rule to surface conflicts.
5. **External attributes in character flow**: Send a `character_creation` query containing `Inteligencia 5` — `ATRIBUTO_PAIR_RE` fails to extract `Inteligencia`, while `build_character_consultation_notes()` emits `"Fuerza 14, Agilidad 12"` / `"Fuerza 15, Intelecto 14"`.
6. **Discord table split**: Pass a >2000-char Markdown string containing a GFM table (`| col | ... |`) to `split_discord_message(text, max_len=2000)` — the split lands mid-table without repeating table headers or preserving table structure.

## Suspected Code Paths

- `agent/src/dmai_agent/rag/chunkers.py:248-288` — `_split_section_blocks()` returns `[full_text]` unconditionally when `has_protected` (table or fence) is True, producing chunks up to 4321 chars; lines `310-318` build `section_ref` from `section.heading_path[-1]` only, discarding parent headings.
- `agent/src/dmai_agent/rag/embeddings.py:39,69-106` — `BgeM3EmbeddingProvider` hardcodes default `max_length=512` with `truncation=True` and approximates sparse lexical weights using L2 hidden-state norms (`torch.norm(last_hidden, p=2, dim=-1)`) instead of BGE-M3's trained lexical linear projection.
- `agent/src/dmai_agent/graph/workflow.py:350-374,403-416,568,624,632,656,665,823,846` — `sources` is computed in `_node_evaluate_threshold()` on `valid_docs` before `_truncate_docs()` runs in `_node_generate_response()` and `prepare_context()`, causing dropped chunks to be cited; `_truncate_docs()` also hard-cuts mid-chunk with `"..."`.
- `agent/src/dmai_agent/graph/workflow.py:309-348,569-571` — `_node_rewrite_query()` injects up to 4 prior turns whose assistant text is only partially sanitized, and `effective_query` replaces the raw user query in `build_user_context_prompt()`.
- `agent/src/dmai_agent/graph/prompts.py:18-33,90-99` — `ANTI_CONTAMINATION_SYSTEM_PROMPT` forces 4 fixed headings (`**Vacíos de información**`, `**Aplicación y ficha**`), bans nested bullets, and omits contradiction-reporting, version-precedence, and inline-attribution rules.
- `discord/src/dmai_discord/bot.py:376-378` — Only appends `guarded_sources` when `"Fuentes del manual:" not in response_text`, failing to overwrite LLM-hallucinated source blocks (unlike `ensure_sources_appended()` in `prompts.py:68-77`).
- `discord/src/dmai_discord/splitter.py:28-55` — `_choose_split_index()` handles `` ``` `` code fences but has no awareness of GFM Markdown tables (`| ... |`).
- `agent/src/dmai_agent/llm/ollama_client.py:150-157` & `discord/src/dmai_discord/ollama_client.py:366-386` — Neither client inspects `done_reason == "length"` to detect or handle truncated LLM generations.
- `agent/src/dmai_agent/graph/character_flow.py:44-47,119,204,208` — `ATRIBUTO_PAIR_RE` and `_TOPIC_KEYWORDS` include non-manual attributes (`Agilidad`, `Intelecto`, `Espíritu`, `Aguante`, `Percepción`) while omitting official attribute `Inteligencia`; consultation notes suggest D&D-like numeric scales (`14`, `15`).
- `agent/src/dmai_agent/rag/metadata.py:17-89` — `DOC_TIPO_MAP` and `DOC_CATEGORIA_MAP` retain obsolete doc IDs (`grimorio_de_hechizos_de_elune`, `lista_de_hechizos_de_nigromancia_csv`) instead of `hechizos_de_elune` / `hechizos_de_nigromancia`, and map `gu_a_de_creaci_n_y_balance_de_hechizos_v1_0` to `magia_arcana`.
- `agent/src/dmai_agent/rag/schemas.py:90-117` — `ChunkPayload` defines only 5 fields with `extra="forbid"` and has no `version` or `status` fields.
- `agent/src/dmai_agent/graph/prefilter.py:12-17` — `HELP_TEMPLATE` is unused dead code contradicted by `docs/CONFIGURACION_AGENTE.md`.
- `docs/manual/gu_a_oficial_de_recursos_del_sistema_v1_0.md:91,123,129,132`, `docs/manual/gu_a_oficial_para_usuarios_de_sombras_v1_0.md:78-79`, `docs/manual/gu_a_oficial_de_caracter_sticas_especiales_de_raza_v1_0.md:69`, `docs/manual/gu_a_oficial_de_heridas_y_sanaci_n_v1_0.md:130`, `docs/manual/gu_a_oficial_de_mascotas_compa_eros_e_invocaciones_versi_n_1_0.md:22`, `docs/manual/gu_a_oficial_de_combate_v1_0.md:137,171`, `docs/manual/gu_a_oficial_para_usuarios_de_nigromancia_v1_0.md:31,89,93`, `docs/manual/gu_a_para_usuarios_de_chi_v1_0.md:107` — Confirmed conflicting rules, inconsistent talent names, draft remarks, and legacy filenames.

## Root Cause Hypothesis

These failures stem from a compounding set of design gaps introduced as the corpus and dual-mode (`api-agent` + `discord-bot`) architecture evolved: (1) chunking protected tables/fences without an upper bound while embedding stayed capped at 512 tokens and prompt assembly truncated by character count *after* source extraction; (2) prompt instructions prioritized anti-hallucination via a rigid 4-section template rather than explicit conflict detection, version precedence, and conditional sections; (3) Discord's client duplicated source-appending and message-splitting logic without parity with `api-agent`'s `ensure_sources_appended()` or table awareness; and (4) manual guides were edited independently across 34 files without cross-file consistency checks or schema-level versioning. **Confidence: high** (every code path and corpus contradiction was directly verified in the repository).

## Proposed Remediation

**Preferred**: Execute the remediation in three prioritized phases (P0 → P1 → P2), followed by a full Qdrant re-ingestion once corpus/chunker/embedding changes land:

1. **P0 — Corpus reconciliation & RAG chunking/embedding coverage**:
   - Reconcile the confirmed contradictions in `docs/manual/` (once canonical values are confirmed by the game designer/Máster — see Open Questions), fix the `33` → `39` talent count, unify `Nigromancia`/`Nigromántico`, remove draft meta-notes (`gu_a_para_usuarios_de_chi_v1_0.md:107`) and dead legacy filenames, and clarify uncatalogued talents.
   - Update `_split_section_blocks()` in `agent/src/dmai_agent/rag/chunkers.py` so oversized Markdown tables are split by row groups while repeating the table header + separator row and section heading path in each sub-chunk, keeping chunks within `max_chars`.
   - Increase `BgeM3EmbeddingProvider.max_length` default in `agent/src/dmai_agent/rag/embeddings.py` from `512` to `1024` or `2048` (configurable via settings) so no chunk is silently truncated during vectorization.
2. **P1 — Traceability, citation alignment & prompt hardening**:
   - In `agent/src/dmai_agent/graph/workflow.py`, compute `prompt_sources = extract_unique_sources(prompt_docs)` *after* `_truncate_docs(valid_docs)` in both `_node_generate_response()` (including timeout fallback using `prompt_docs[:2]`) and `prepare_context()`, returning `prompt_sources` in state/API response and `ensure_sources_appended()`.
   - In `discord/src/dmai_discord/bot.py`, strip any existing `"Fuentes del manual:"` block from `response_text` before appending verified `guarded_sources` (matching `ensure_sources_appended()`).
   - In `agent/src/dmai_agent/rag/chunkers.py`, include the full heading hierarchy (`" > ".join(section.heading_path)`) in `payload.fuente` so repeated subheadings (e.g. `Balance v1.0`) are unambiguous.
   - Refine `ANTI_CONTAMINATION_SYSTEM_PROMPT` in `agent/src/dmai_agent/graph/prompts.py`: add explicit conflict-detection and version-precedence rules, request inline source attribution when multiple guides are used, make `**Aplicación y ficha**` and `**Vacíos de información**` conditional (only when applicable), and relax the blanket ban on nested bullets.
3. **P2 — Validation, character flow, metadata, Discord tables & docs**:
   - Inspect `done_reason == "length"` in both Ollama clients (`agent/src/dmai_agent/llm/ollama_client.py` and `discord/src/dmai_discord/ollama_client.py`), log a warning, and append a truncation notice or clean dangling empty list items/headings.
   - Update `agent/src/dmai_agent/graph/character_flow.py` to match the 7 official manual attributes (adding `Inteligencia`, removing external attributes) and use manual-accurate example scales (Novato ≤ 3, Normal ≤ 6).
   - Update `DOC_TIPO_MAP` / `DOC_CATEGORIA_MAP` in `agent/src/dmai_agent/rag/metadata.py` for `hechizos_de_elune`, `hechizos_de_nigromancia`, and `gu_a_de_creaci_n_y_balance_de_hechizos_v1_0` (`general` or `reglas_sistema`).
   - Add optional `version` and `status` metadata fields (with defaults for backward compatibility) to `ChunkPayload` in `agent/src/dmai_agent/rag/schemas.py`.
   - Enhance `discord/src/dmai_discord/splitter.py` to avoid splitting inside GFM tables (or repeat table headers when a table exceeds `max_len`).
   - Synchronize `docs/CONFIGURACION_AGENTE.md` with actual code behavior and remove unused `HELP_TEMPLATE` from `prefilter.py` (or document its removal).

**Alternatives**:
- **Split into separate bug fixes by priority (P0, P1, P2)** instead of one large PR: lowers review risk and lets P1 citation/prompt fixes ship without waiting on game-designer decisions for P0 corpus contradictions.
- **Keep `ChunkPayload` at 5 fields for now** and defer `version`/`status` schema migration to a dedicated feature spec, avoiding Qdrant payload index churn during this bug fix.

**Files likely to change**:
- `agent/src/dmai_agent/rag/chunkers.py`
- `agent/src/dmai_agent/rag/embeddings.py`
- `agent/src/dmai_agent/rag/metadata.py`
- `agent/src/dmai_agent/rag/schemas.py`
- `agent/src/dmai_agent/graph/workflow.py`
- `agent/src/dmai_agent/graph/prompts.py`
- `agent/src/dmai_agent/graph/character_flow.py`
- `agent/src/dmai_agent/graph/prefilter.py`
- `agent/src/dmai_agent/llm/ollama_client.py`
- `discord/src/dmai_discord/bot.py`
- `discord/src/dmai_discord/splitter.py`
- `discord/src/dmai_discord/ollama_client.py`
- `docs/CONFIGURACION_AGENTE.md`
- `docs/manual/*.md` (8 affected manual guides)

**Tests to add or update**:
- `agent/tests/unit/test_chunkers_markdown.py` — Verify large Markdown tables split cleanly with repeated headers under `max_chars` and `payload.fuente` preserves full heading hierarchy.
- `agent/tests/unit/test_payload_validation.py` — Verify `hechizos_de_elune`, `hechizos_de_nigromancia`, and `gu_a_de_creaci_n_y_balance_de_hechizos_v1_0` metadata mappings (and `version`/`status` fields if added).
- `agent/tests/unit/test_langgraph_flow.py` — Verify `sources` in both `ainvoke()` and `prepare_context()` only include chunks surviving `_truncate_docs()` (and `prompt_docs[:2]` on timeout fallback), and verify updated prompt instructions.
- `agent/tests/unit/test_character_flow.py` — Verify `Inteligencia` extraction, rejection/removal of external attributes (`Intelecto`, `Agilidad`), and manual-accurate scale examples in consultation notes.
- `agent/tests/unit/test_ollama_client.py` & `discord/tests/unit/test_ollama_client.py` — Verify `done_reason == "length"` detection/handling.
- `discord/tests/integration/test_bot_handlers.py` — Verify bot replaces LLM-generated `"Fuentes del manual:"` blocks with verified `guarded_sources`.
- `discord/tests/unit/test_splitter.py` — Verify GFM tables are not broken mid-table when splitting messages > 2000 chars.

## Risks & Considerations

- **Re-ingestion required**: Any changes to `docs/manual/`, `chunkers.py` (table splitting, full heading path in `fuente`), `embeddings.py` (`max_length`), `metadata.py`, or `schemas.py` require re-running Qdrant ingestion (`ingest`) so live vectors and payloads reflect the fixes.
- **Embedding compute/VRAM impact**: Raising `BgeM3EmbeddingProvider.max_length` from `512` to `1024`–`2048` increases memory and ingestion latency on CPU/GPU; splitting oversized tables first keeps most chunks well under 1024 tokens, minimizing runtime overhead.
- **Schema backward compatibility**: `ChunkPayload` uses `ConfigDict(extra="forbid")`; adding `version`/`status` fields requires defaults or a coordinated full re-index so existing Qdrant points do not fail Pydantic validation during retrieval.
- **Prompt regression risk**: Relaxing the 4-section template in `ANTI_CONTAMINATION_SYSTEM_PROMPT` may affect existing unit tests asserting exact prompt strings or output sections; update assertions carefully and test with the local Ollama model.

## Open Questions

- [NEEDS CLARIFICATION: For the 4 manual corpus contradictions, which values are canonical?
  1. Sombras short-rest limit: **1** (`gu_a_oficial_para_usuarios_de_sombras_v1_0.md`) or **2** (`gu_a_oficial_de_recursos_del_sistema_v1_0.md`)?
  2. Short rest duration: **15–30 min** or **30–60 min**?
  3. *Suelo Putrefacto* damage trigger: **after 2 turns** (`combate_v1_0.md`) or **start of 3rd consecutive turn** (`nigromancia_v1_0.md`)?
  4. Uncatalogued talents (`Ambidiestro Ágil`, `Ambidiestro Robusto`, `Centinela`): should they be added to `gu_a_oficial_de_atributos_y_talentos_v1_0.md` or replaced with existing official talents?]
- [NEEDS CLARIFICATION: Should `ChunkPayload` in `schemas.py` add `version`/`status` fields in this fix (requiring a full Qdrant re-index), or defer schema changes to a separate task?]
- [NEEDS CLARIFICATION: Should `/speckit-bug-fix` apply all P0+P1+P2 fixes in one pass, or only code fixes first while corpus rule decisions are confirmed?]
