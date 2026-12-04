# Bug Verification: RAG Pipeline, Grounding, Citation, and Corpus Consistency Failures

- **Slug**: rag-pipeline-corpus-failures
- **Tested**: 2026-12-03T13:15:30+01:00
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: partial

## Summary

All code fixes, all 9 targeted new/updated tests, and both full regression suites (`agent`: 120 passed; `discord`: 81 passed) pass with zero regressions, and all 4 major manual contradictions plus chunk sizing and citation alignment are resolved. The result is marked **partial** because (1) 3 missed occurrences of the legacy talent name `Nigromántico` remain in `docs/manual/`, and (2) live Qdrant re-ingestion, live `BgeM3EmbeddingProvider._encode_batch()` tokenization/encoding, and live Ollama end-to-end querying were not exercised in this offline verification pass.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction #1 (post-fix): Chunking & embedding `max_length` | `cd agent; uv run python -c "chunk_manual_directory('../docs/manual', max_chars=1800)..."` | pass | 34 docs, 772 chunks, max body 1,693 chars (`0` > 1,800), max enriched 2,121 chars, 366 chunks with `H1 > H2` `fuente`; `BgeM3EmbeddingProvider` default & `Settings.embedding_max_length` both `1024`. Live BGE-M3 encoding skipped (heavy model). |
| Reproduction #2 (post-fix): Pre-truncation citation leak | `cd agent; uv run pytest -v tests/unit/test_langgraph_flow.py::test_sources_aligned_after_context_truncation_in_ainvoke_and_prepare_context` | pass | `ainvoke()`, `prepare_context()`, and timeout fallback (`prompt_docs[:2]`) only cite post-truncation chunks. |
| Reproduction #3 (post-fix): Discord LLM citation bypass | `cd discord; uv run pytest -v tests/integration/test_bot_handlers.py::test_bot_replaces_llm_hallucinated_sources_block_with_guarded_sources` | pass | LLM-authored `Fuentes del manual:` block is stripped and replaced by verified `guarded_sources`. |
| Reproduction #4 (post-fix): Corpus consistency & prompt rules | Static verification script over `docs/manual/*.md` + `ANTI_CONTAMINATION_SYSTEM_PROMPT` inspection | partial | Sombras cap (`1`), short rest (`30–60 min`), talent count (`42` + 3 new combat talents), *Suelo Putrefacto* (3rd turn), draft notes (`0`), legacy filenames (`0`), and prompt conflict/version rules all pass. **Leftover**: `Nigromántico` still appears as a talent name in `gu_a_oficial_para_usuarios_de_nigromancia_v1_0.md` (L9, L15) and `gu_a_oficial_de_razas_y_linajes_v1_0.md` (L35). |
| Reproduction #4 (live E2E): Qdrant re-ingest + Ollama query | Live re-ingestion & end-to-end LLM query | skipped | Requires running Qdrant/Ollama services and mutating the live vector index (listed as a follow-up in `fix.md`). |
| Reproduction #5 (post-fix): External attributes in character flow | `cd agent; uv run pytest -v tests/unit/test_character_flow.py::test_character_flow_official_attributes_and_manual_scales` | pass | `Inteligencia` extracted; external attributes ignored; manual scales emitted. |
| Reproduction #6 (post-fix): Discord GFM table split | `cd discord; uv run pytest -v tests/unit/test_splitter.py::test_splitter_preserves_gfm_tables_with_repeated_headers` | pass | Tables split on row boundaries with repeated header + separator rows under `max_len`. |
| New / updated tests (`agent`) | `cd agent; uv run pytest -v <6 targeted tests>` | pass | 6 passed in 0.63s. |
| New / updated tests (`discord`) | `cd discord; uv run pytest -v <3 targeted tests>` | pass | 3 passed in 0.43s. |
| Regression suite (`agent`) | `cd agent; $env:OLLAMA_BASE_URL='http://localhost:11434'; $env:OLLAMA_MODEL='test-model'; uv run pytest -q` | pass | 120 passed, 19 warnings in 7.85s. |
| Regression suite (`discord`) | `cd discord; uv run pytest -q` | pass | 81 passed in 0.72s. |
| Lint / type-check | `uv run ruff check src tests` (in `agent` and `discord`) | not-run | `ruff` is not installed in either project virtualenv. |

## Output Excerpts

- **Targeted tests (`agent`)**:
  ```text
  ======================= 6 passed, 17 warnings in 0.63s ========================
  ```
- **Targeted tests (`discord`)**:
  ```text
  ============================== 3 passed in 0.43s ==============================
  ```
- **Regression suite (`agent`)**:
  ```text
  120 passed, 19 warnings in 7.85s
  ```
- **Regression suite (`discord`)**:
  ```text
  81 passed in 0.72s
  ```
- **Corpus chunking & config verification**:
  ```text
  docs=34 chunks=772 max_enriched=2121 max_body=1693 over_1800_body=0 full_hierarchy_chunks=366 versions=['v1.0', 'v2.0']
  provider_default_max_length=1024 settings_max_length=1024
  prompt_conflict_rule=True prompt_version_rule=True
  ```
- **Remaining `Nigromántico` talent-name occurrences**:
  ```text
  gu_a_oficial_para_usuarios_de_nigromancia_v1_0.md:L9  — El talento **Nigromántico** (Inteligencia) engloba...
  gu_a_oficial_para_usuarios_de_nigromancia_v1_0.md:L15 — ...el atributo **Inteligencia (INT)** y el talento **Nigromántico**...
  gu_a_oficial_de_razas_y_linajes_v1_0.md:L35           — **+2** Res. Pérdida de Control<br>**+1** Nigromántico
  ```

## Residual Risks

- **3 remaining `Nigromántico` talent-name references**: `docs/manual/gu_a_oficial_para_usuarios_de_nigromancia_v1_0.md` (lines 9, 15) and `docs/manual/gu_a_oficial_de_razas_y_linajes_v1_0.md` (line 35) still use `Nigromántico` instead of the canonical talent name `Nigromancia` (`gu_a_oficial_de_atributos_y_talentos_v1_0.md:93`).
- **Live Qdrant index still stale until re-ingestion**: The fixed chunks, `H1 > H2` `fuente` paths, `version`/`status` payload fields, `max_length=1024` embeddings, and reconciled manual text will not take effect in production until `cd agent && uv run python -m dmai_agent.rag.ingest --manual-dir ../docs/manual` is executed against the live Qdrant instance.
- **Live Ollama / BGE-M3 end-to-end behavior unverified**: Prompt adherence (contradiction reporting, conditional sections) with the local Ollama model and full-corpus `BgeM3EmbeddingProvider` tokenization/memory footprint at `max_length=1024` were not run live in this pass.
- **No linter/type-checker executed**: `ruff` is not installed in the virtual environments.

## Recommendation

Hold before closing — fix the 3 remaining `Nigromántico` → `Nigromancia` talent-name references in `docs/manual/`, re-run Qdrant ingestion (`uv run python -m dmai_agent.rag.ingest --manual-dir ../docs/manual`), and smoke-test the Sombras short-rest and *Suelo Putrefacto* queries against the live Qdrant + Ollama stack. Once those pass, this bug can be closed.
