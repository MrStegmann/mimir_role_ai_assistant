# Bug Fix: Retrieval misses, hallucinated rule exception, and LaTeX leaks in Corrida 5 (Mimir RAG)

- **Slug**: calibration-run5-failures
- **Fixed**: 2026-12-21T18:27:53+01:00
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

Fixed the three targeted Corrida 5 defects in `rules_rag` with minimal, deterministic changes: extended normative reranking and domain synonym expansion in `retrieval.py` (covering `Principios Fundamentales`, overview talent counts without hardcoding `42`, and penalizing spell-creation checklists on combat-interruption queries), added a conservative post-generation LaTeX sanitizer in `generation.py` applied before truncation, and tightened `FIDELITY_SYSTEM_PROMPT` in `prompts.py` to flag cross-mechanic extrapolation of creation/balance rules.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `agent/src/dmai_agent/graph/rules_rag/retrieval.py` | modified | Extended `_NORMATIVE_HEADER_RE`, added domain synonym expansions for rune AdO and talent-count queries (structural keywords, no literal `42`), boosted overview/count chunks (`+0.06`), and penalized spell-creation workflow/audit checklists (`-0.08`) on combat-interruption queries. |
| `agent/src/dmai_agent/graph/rules_rag/generation.py` | modified | Added `_strip_latex_math()` (and exported it in `__all__`) to unwrap `$$...$$`, command-containing `$...$`, simple numeric/dice/comparison `$...$`, and bare `\text{...}` while preserving prose and currency. Applied before `truncate_answer()` in both `generate_draft()` and `regenerate_once()`. |
| `agent/src/dmai_agent/graph/rules_rag/prompts.py` | modified | Clarified in `FIDELITY_SYSTEM_PROMPT` rule 1 (`"invented"`) that applying a creation/balance checklist rule (e.g., spell-design `M >= 4`) to a different mechanic (e.g., combat interruption) counts as an unsupported extrapolation. |
| `agent/tests/unit/test_rules_rag_retrieval.py` | added tests | Added regression tests for `TC-D01`, `TC-F01`, and `TC-B02` pre-cutoff reranking. |
| `agent/tests/unit/test_rules_rag_generation.py` | added file | Added parametrized tests for `_strip_latex_math()` and integration tests confirming `generate_draft()` and `regenerate_once()` sanitize LaTeX. |

## Diff Highlights (optional)

- `retrieval.py`: `_NORMATIVE_HEADER_RE` now matches `principios\s+fundamentales`, `leyes\s+generales`, and `vulnerabilidad(?:\s+r[uú]nica)?`.
- `retrieval.py`: `_QUERY_COUNT_RE` boosts overview headers or chunks containing both `atributos principales` and `talentos asociados` by `+0.06`; `_QUERY_COMBAT_INTERRUPT_RE` (when not `_QUERY_CREATION_RE`) penalizes `flujo de trabajo paso a paso` / `auditoría de seguridad` by `-0.08`.
- `generation.py`: `_strip_latex_math()` normalizes `\text{...}`/`\mathrm{...}`/`\mathbf{...}`, `\times` → `×`, `\ge`/`\geq` → `≥`, `\le`/`\leq` → `≤`, `\rightarrow`/`\to` → `→`, `\pm` → `±`, `\cdot` → `·` without matching multi-word currency spans like `$100 y luego $50`.

## Tests Added or Updated

- `agent/tests/unit/test_rules_rag_retrieval.py::test_pre_cutoff_reranking_prefers_principios_fundamentales_for_tc_d01` — confirms `1. Principios Fundamentales de Diseño y Balance` beats `Ejemplo A` / `Ejemplo B` for `TC-D01`.
- `agent/tests/unit/test_rules_rag_retrieval.py::test_pre_cutoff_reranking_retains_overview_talent_count_for_tc_f01` — confirms the intro chunk with `7 Atributos Principales` / `42 Talentos asociados` survives cutoff over `FUE (Parte 2/3)` and `Resumen de Cambios`.
- `agent/tests/unit/test_rules_rag_retrieval.py::test_pre_cutoff_reranking_penalizes_spell_creation_checklist_on_tc_b02` — confirms combat-interruption rules beat `5. Flujo de Trabajo Paso a Paso para Crear un Hechizo` / `Auditoría de Seguridad`.
- `agent/tests/unit/test_rules_rag_generation.py::test_strip_latex_math_cases` — covers `$3\text{d}6$`, `$1\text{ turno}$`, `$2$`, `$4$`, `$M \ge 4$`, `$2 \times 3$`, `$$...$$`, bare `\text{...}`, currency `$100 y luego $50`, and plain prose.
- `agent/tests/unit/test_rules_rag_generation.py::test_generate_draft_sanitizes_latex` — confirms `generate_draft()` strips LaTeX before returning.
- `agent/tests/unit/test_rules_rag_generation.py::test_regenerate_once_sanitizes_latex` — confirms `regenerate_once()` strips LaTeX before returning.

## Local Verification

- Commands run:
  - `agent\.venv\Scripts\pytest.exe agent\tests\unit\test_rules_rag_*.py -v` (all 8 test modules) → **151 passed, 1 failed** (typo in new test passing `status="invented"` to `UnsupportedClaim`, which forbids extra fields).
  - After fixing `UnsupportedClaim(claim=..., reason=...)`: `agent\.venv\Scripts\pytest.exe agent\tests\unit\test_rules_rag_generation.py -v` → **10 passed, 0 failed** (152/152 total across `rules_rag` unit tests).
- Manual checks: none (real-model Corrida 6 E2E validation is deferred to `/speckit-bug-test`).

## Deviations from Assessment

None. Two open questions were resolved conservatively following the assessment's own risk guidance: avoided embedding the literal number `42` in `retrieval.py` (used structural keywords `atributos principales talentos asociados arquitectura general`), and kept `_strip_latex_math()` scoped to `rules_rag/generation.py`.

## Follow-ups

- Run `/speckit-bug-test slug=calibration-run5-failures` (and targeted/full Corrida 6 against `qwen3:4b-q4km`) to confirm `TC-D01`, `TC-B02`, `TC-F01`, LaTeX cleanliness, and the GO threshold (`>= 85%` global, `0` zeros in Block A).
- Consider optionally addressing the secondary partial omissions noted in `assessment.md` (`TC-E03`, `TC-B03`, `TC-B04`, `TC-D02`) only if Corrida 6 still falls short of the GO threshold.
