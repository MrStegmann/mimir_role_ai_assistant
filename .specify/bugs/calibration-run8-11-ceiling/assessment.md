# Bug Assessment: Calibration Runs 8–11 Ceiling (Model vs. Code/Prompts)

- **Slug**: calibration-run8-11-ceiling
- **Created**: 2026-12-23
- **Source**: pasted text (SOT analysis of `docs/calibration_results_8.md`, `docs/calibration_results_9.md`, `docs/calibration_results_10.md`, and `docs/calibration_results_11.md`)
- **Verdict**: valid
- **Severity**: high

## Report (verbatim or summarized)

Deep analysis of the last 4 E2E calibration audits (Runs 8–11, `19/19` cases each against `qwen3:4b-q4km`, `prompt_version: rules_rag_v3`, `RAG_CONTEXT_MAX_CHARS: 4500`, `TOTAL_K: 6`) to determine how much of the current state is limited by the model vs. code and prompts:

- **Infrastructure & deterministic guardrails are mature** (`0/19` `ERROR` / `temporary_unavailable`, `0` `rules_rag_fidelity_parse_error`, `0` `output_guard` blocks since `eb36767`, `0` LaTeX / `Fragmento N` / file leaks since `eb36767`, `TC-F01` `42 talentos` recovered 4/4 runs since `5fc18b9`).
- **Strict score plateaus at `60.5–63.2 %` (`23–24 / 38`)**, while benevolent score fluctuates **`81.6–92.1 %` (`31–35 / 38`)**.
- **Controlled pairs with zero code changes prove high stochastic variance:**
  - Run 8 → Run 9 (identical commit `5fc18b9`): benevolent score swung **`+5.2 pp`** (`81.6 % → 86.8 %`); `TC-C01` flipped `0/0 → 1/2`, `TC-A03` `1/1 → 0/0`, `TC-D03` `1/1 → 1/2`, `TC-F02` `0/1 → 1/1`.
  - Run 10 → Run 11 (identical commit `a2d94d5`): benevolent score swung **`-5.3 pp`** (`92.1 % → 86.8 %`); `TC-C01` flipped `0/1` (missed `M=4` violation) → `0/0` (detected `M=4` violation, rejected by verifier false positive), `TC-D03` `1/2 → 1/1` (self-contradiction returned), `TC-E02` `1/2 → 2/2`.
- **Attribution split (SOT):**
  - **~65–70 % model limitation (`qwen3:4b-q4km`)**: self-verification false positives (`TC-C01` Runs 8 and 11), stochastic variance, ignoring negative/explicit prompt rules already present (`TC-A03` 4/4, `TC-F02` Runs 8/10, LaTeX Run 9), self-contradictions (`TC-D03` Runs 8/11), and omitting secondary rubric nuances (`TC-B02/B03/B04`, `TC-D02`, `TC-E03`, `TC-F01`).
  - **~30–35 % code/architecture/prompt limitation**: hardcoded `temperature=0.25` in `generate_draft` (vs. `OLLAMA_TEMPERATURE: 0.2` reported in audit metadata), overloaded `GENERATION_SYSTEM_PROMPT` Rule #8 (instruction dilution), binary `no_data_cutoff` discarding the entire answer on a single verifier false positive, and delegating deterministic structural checks (`TC-A03` restricted CSV notice, `TC-C01` binding `M >= 4` action-limit check) to the 4B LLM.

## Symptom

Across identical code commits, E2E calibration results oscillate by `±5 pp` in benevolent score and plateau at `60.5–63.2 %` strict (`NO-GO` under the `>= 70 %` strict threshold). Valid answers are occasionally discarded wholesale (`TC-C01` → `no_data_cutoff` in Runs 8 and 11) due to false positives from the `qwen3:4b-q4km` self-verifier, while explicit negative/structural prompt rules (`TC-A03` opening CSV disclaimer, `TC-D03` Tipo 1 example coherence) fail intermittently or consistently despite already being written in the system prompt.

## Reproduction

1. Run the `19/19` E2E calibration suite against `POST http://127.0.0.1:8000/agent/query` with `qwen3:4b-q4km`, `OLLAMA_THINK: false`, `RAG_CONTEXT_MAX_CHARS: 4500`, `RULES_RAG_VERIFY_TIMEOUT_SECONDS: 90.0`, `RULES_RAG_SCORE_THRESHOLD: 0.25`, `PER_QUERY_K: 5`, `TOTAL_K: 6`, and clean sessions (`admin:calib*-*`).
2. Repeat the suite back-to-back with no code changes (mirroring Runs 8→9 on `5fc18b9` and Runs 10→11 on `a2d94d5`).
3. Observe:
   - Case-level flips and `±5 pp` benevolent swing across identical commits (`TC-C01`, `TC-D03`, `TC-E02`, `TC-F02`).
   - `TC-A03` failing to open with `"Esa regla no consta en el CSV."` in `4/4` runs despite Rule #7 in `prompts.py`.
   - `TC-C01` dropping to `no_data_cutoff` (`0/0`) in Runs 8 and 11 when `fidelity_verify` flags a valid abstention or a correct rule-violation diagnosis as `unsupported`.
   - [NEEDS CLARIFICATION: Exact retrieved chunk contents after `_apply_evidence_budget` (4500 chars) are not logged in `calibration_results_8..11.md`, so it is unconfirmed whether omitted strict nuances in `TC-B03`, `TC-D02`, `TC-E03`, and `TC-F01` are absent from the prompt context or dropped by the 4B generator.]

## Suspected Code Paths

- `agent/src/dmai_agent/graph/rules_rag/generation.py:147` — `generate_draft()` hardcodes `temperature=0.25` (with `options={"num_predict": 1024, "repeat_penalty": 1.08, "top_k": 40, "top_p": 0.9}`), contradicting the `OLLAMA_TEMPERATURE: 0.2` reported in audit metadata and amplifying stochastic drift between identical runs.
- `agent/src/dmai_agent/graph/rules_rag/prompts.py:32-33` — `FIDELITY_SYSTEM_PROMPT` rules 2–3 already instruct the verifier that self-confirmed reasons and honest abstentions must be `"supported"`, proving that `TC-C01` false positives in Runs 8 and 11 are primarily a 4B verifier reasoning failure (confusing a user's illegal premise with a draft contradiction).
- `agent/src/dmai_agent/graph/rules_rag/prompts.py:52-54` — `GENERATION_SYSTEM_PROMPT` rules 6–8: Rule #7 (`"abre la respuesta indicando explícitamente que esa regla no consta en el CSV"`) is ignored 4/4 times by `TC-A03`; Rule #8 has accumulated ad-hoc per-test patches (`DoT`, `runas Tipo 1`, `IPB = M + AC + N`, illustrative examples), diluting attention in a quantized 4B model.
- `agent/src/dmai_agent/graph/rules_rag/fidelity.py:_to_verdict()` — Maps *any* single `"contradicted"` or `"invented"` item out of up to 8 checks to `supported=False`.
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py:558-595` — `_node_fidelity_verify()` transitions directly to `decision="no_data_cutoff"` and overwrites the entire response with `INSUFFICIENT_EVIDENCE_MESSAGE` when `attempts >= self.max_generation_attempts` and `verdict.supported` is `False`, amplifying a single verifier false positive into a `0/0` score.
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py:438-448` — `csv_rows_used` is already computed in `_node_retrieve_merge()`, so a deterministic restricted-CSV disclaimer prefix does not require LLM compliance.
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py:677-686` — `_sources_safe_response()` passes all four full system prompts to `verify_output()`, so larger literal prompt templates increase false-positive `system_prompt_leak` risk (as seen in `TC-A03` Run 9 prior to `eb36767`).
- `agent/src/dmai_agent/graph/rules_rag/prompts.py:_apply_evidence_budget()` — Enforces `context_max_chars=4500`, which may silently truncate secondary strict-rubric details on multi-chunk queries.

## Root Cause Hypothesis

The current performance ceiling is **dual-factor, dominated by `qwen3:4b-q4km` (~65–70 %)** and compounded by **code/prompt design choices (~30–35 %)**. All deterministic engineering fixes in `5fc18b9` and `eb36767` (`parse_error=0`, `TC-F01` `42 talentos`, `output_guard` `min_window=64`, `_strip_latex_math`) held at 100 % stability across subsequent runs, whereas prompt-only fixes regressed or oscillated (`±5 pp` on identical commits). Specifically: (1) the same 4B model acts as generator and judge, misclassifying user-premise violations and abstentions as `unsupported`; (2) `generate_draft` runs at hardcoded `temperature=0.25` instead of `0.0–0.1`; (3) Rule #8 in `GENERATION_SYSTEM_PROMPT` suffers from instruction dilution; (4) `_node_fidelity_verify` enforces an all-or-nothing `no_data_cutoff` even for a single disputed claim; and (5) structural checks like restricted-CSV disclaimers (`TC-A03`) remain prompt-only instead of deterministic code. **Confidence: high.**

## Proposed Remediation

**Preferred** (low-risk deterministic code/prompt fixes without requiring an immediate model swap):
1. **Stabilize generation temperature**: Change `generate_draft()` in `generation.py` from hardcoded `temperature=0.25` (and consider removing/tightening `top_k=40, top_p=0.9` or making it configurable via client/settings) to `0.0–0.1` so repeated runs on identical commits stop oscillating by `±5 pp`.
2. **Deterministic restricted-CSV disclaimer (`TC-A03`)**: In `subgraph.py` (`_node_respond_verified` / post-processing), when the user query expresses a CSV-only constraint (e.g., *"solo tengo un/el CSV"*) and `csv_rows_used == 0`, deterministically prepend a concise notice that the rule is not present in the CSV instead of relying on Rule #7 compliance.
3. **Clarify verifier rule for user-premise violations & harden cutoff behavior**: In `prompts.py` (`FIDELITY_SYSTEM_PROMPT`), add one explicit concise clause stating that flagging a user-proposed violation (*"X viola la regla Y porque Y exige Z"*) is `"supported"` whenever the evidence confirms Y requires Z. Keep Rule #8 in `GENERATION_SYSTEM_PROMPT` trimmed and concise to reduce instruction dilution rather than adding more test-specific patches.
4. **Log evidence-budget truncation diagnostics (observability)**: Optionally log which chunk IDs and character counts survived `_apply_evidence_budget()` (without logging raw secrets/user PII) so the next calibration run can cleanly separate retrieval/truncation gaps from 4B synthesis omissions on `TC-B03`, `TC-D02`, `TC-E03`, and `TC-F01`.

**Alternatives**:
- **Upgrade the verifier (or both generator & verifier) to a stronger model (`8B–14B` or API judge)**: Highest expected gain for breaking the `60.5–63.2 %` strict ceiling and eliminating `TC-C01` / `TC-D03` reasoning failures, at the trade-off of higher VRAM/latency or API cost.
- **Soften `no_data_cutoff` on `attempts == max_generation_attempts` when `unsupported_count == 1`**: Reduces total `0/0` losses from single verifier false positives (`TC-C01` Runs 8 & 11), at the trade-off of potentially letting one genuinely wrong factual claim through unless scoped carefully (e.g., only on audit/abstention responses).

**Files likely to change**:
- `agent/src/dmai_agent/graph/rules_rag/generation.py`
- `agent/src/dmai_agent/graph/rules_rag/prompts.py`
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py`
- `agent/tests/unit/test_rules_rag_generation.py`
- `agent/tests/unit/test_rules_rag_subgraph.py`
- `agent/tests/unit/test_rules_rag_fidelity.py`

**Tests to add or update**:
- Unit test confirming `generate_draft()` uses the lowered deterministic temperature (`<= 0.1` or configured setting) instead of hardcoded `0.25`.
- Unit test in `test_rules_rag_subgraph.py` verifying that a CSV-restricted query with `csv_rows_used == 0` deterministically prepends the missing-in-CSV notice without duplicating it if the LLM already included one, and does not trigger `output_guard`.
- Unit/contract test in `test_rules_rag_fidelity.py` checking `FIDELITY_SYSTEM_PROMPT` contains the user-premise-violation rule and does not regress existing abstention/arithmetic checks.
- Regression check ensuring trimming `GENERATION_SYSTEM_PROMPT` does not weaken existing LaTeX, version-comparison, or out-of-domain guardrails.

## Risks & Considerations

- **Determinism vs. Mímir voice**: Lowering `generate_draft` temperature to `0.0–0.1` may make phrasing slightly more rigid, though calibration prioritizes rule accuracy and reproducibility over stylistic variation.
- **Prompt regression risk**: Trimming Rule #8 in `prompts.py` must preserve the core constraints (DoT timing, Tipo 1 bounds, 3-part design audit) and be re-verified via unit tests and a back-to-back calibration pair.
- **Diminishing returns on `qwen3:4b-q4km`**: Code/prompt fixes can eliminate stochastic drift, `TC-A03`, and reduce `TC-C01` false positives, but are unlikely alone to push the strict score past `70 %` without evaluating a stronger model for generation/verification or verifying chunk truncation limits.
- **False-positive `output_guard` coupling**: Any new literal phrase added to `GENERATION_SYSTEM_PROMPT` or deterministic prefixes must be checked against `_sources_safe_response()` (`min_window=64`).

## Open Questions

- [NEEDS CLARIFICATION: Should `/speckit-bug-fix` apply only the deterministic code/prompt fixes on `qwen3:4b-q4km`, or also evaluate switching the verifier/generator model (e.g., `8B–14B`)?]
- [NEEDS CLARIFICATION: What target temperature should `generate_draft()` use (`0.0` for maximum determinism vs. `0.1` for slight voice variety), and should it read from `OLLAMA_TEMPERATURE` config instead of being hardcoded?]
- [NEEDS CLARIFICATION: Should we keep strict fail-closed `no_data_cutoff` when `unsupported_count == 1` on `attempts == 2`, or add a scoped exception for abstention/audit cases?]
