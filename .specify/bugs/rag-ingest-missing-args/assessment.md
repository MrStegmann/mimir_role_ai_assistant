# Bug Assessment: `dmai_agent.rag.ingest` fails with no arguments when following quickstart

- **Slug**: rag-ingest-missing-args
- **Created**: 2026-11-27T00:58:00+01:00
- **Source**: pasted text
- **Verdict**: valid
- **Severity**: low

## Report (verbatim or summarized)

> ```text
> PS D:\Github\DMAI\agent> uv run python -m dmai_agent.rag.ingest
> ...
> 2026-11-27 00:56:08.545 | ERROR    | __main__:_async_main:187 - Debe especificar al menos --manual-dir o --query. | {}
> ```

## Symptom

Running `uv run python -m dmai_agent.rag.ingest` from `agent/` without CLI flags (as instructed in `specs/002-rag-agent-guardrails/quickstart.md`) exits with code `1` and logs `Debe especificar al menos --manual-dir o --query.` instead of ingesting the corpus from `docs/manual/` or showing usage guidance.

## Reproduction

1. Open a shell in `d:\Github\DMAI\agent`.
2. Run `uv run python -m dmai_agent.rag.ingest` (matching `specs/002-rag-agent-guardrails/quickstart.md:22-23`).
3. Observe exit code `1` and log output: `ERROR | __main__:_async_main:187 - Debe especificar al menos --manual-dir o --query.`

## Suspected Code Paths

- `specs/002-rag-agent-guardrails/quickstart.md:20-24` — instructs running `uv run python -m dmai_agent.rag.ingest` from `agent/` without `--manual-dir ../docs/manual` (unlike `specs/001-corpus-rag-qdrant/quickstart.md:51`).
- `agent/src/dmai_agent/rag/ingest.py:137-142` — defines `--manual-dir` with `default=None` instead of falling back to `Settings.manual_dir`.
- `agent/src/dmai_agent/rag/ingest.py:186-188` — rejects invocation with `logger.error("Debe especificar al menos --manual-dir o --query.")` and returns `1` when both `args.manual_dir` and `args.query` are `None`.
- `agent/src/dmai_agent/config.py:25` — defines `manual_dir: Path = Path("docs/manual")` on `Settings`, which is currently unused by `ingest.py` and is relative to the repository root rather than `agent/`.

## Root Cause Hypothesis

`specs/002-rag-agent-guardrails/quickstart.md` omitted the `--manual-dir ../docs/manual` argument required by `dmai_agent.rag.ingest`, while `ingest.py` requires at least one of `--manual-dir` or `--query` rather than defaulting to `settings.manual_dir` when invoked bare. Confidence: high.

## Proposed Remediation

**Preferred**: Update `specs/002-rag-agent-guardrails/quickstart.md` line 23 to pass `--manual-dir ../docs/manual` (consistent with `specs/001-corpus-rag-qdrant/quickstart.md:51`), AND optionally make `dmai_agent.rag.ingest` fall back to `settings.manual_dir` (resolving `../docs/manual` when run from `agent/` if `docs/manual` does not exist in CWD) or print `parser.print_help()` alongside a clearer message when no flags are provided.

**Alternatives**:
- Documentation-only fix: only update `specs/002-rag-agent-guardrails/quickstart.md:23` to include `--manual-dir ../docs/manual`. Trade-off: minimal and zero risk to CLI behavior, but leaves `Settings.manual_dir` unused and bare `python -m dmai_agent.rag.ingest` failing.
- Code-only fix: make `ingest.py` default to `settings.manual_dir` when neither `--manual-dir` nor `--query` is passed. Trade-off: running bare `python -m dmai_agent.rag.ingest` would immediately start embedding/indexing instead of being a safe no-op; also requires handling CWD (`agent/` vs repo root) for `Path("docs/manual")`.

**Files likely to change**:
- `specs/002-rag-agent-guardrails/quickstart.md`
- `agent/src/dmai_agent/rag/ingest.py` (if adding fallback to `settings.manual_dir`)
- `agent/tests/unit/test_ingest_cli.py` or `agent/tests/integration/test_hybrid_retriever.py` (if changing CLI behavior)

**Tests to add or update**:
- If `ingest.py` CLI behavior is changed: unit test `build_arg_parser()` / `_async_main()` for bare invocation (either defaulting to resolved `settings.manual_dir` or returning non-zero with help).

## Risks & Considerations

- If bare `python -m dmai_agent.rag.ingest` is changed to auto-ingest `settings.manual_dir`, accidental bare runs will load `BAAI/bge-m3` and write to Qdrant/TinyDB; keeping explicit `--manual-dir` in `quickstart.md` avoids surprises.
- `Settings.manual_dir` defaults to `Path("docs/manual")`, which does not exist when CWD is `agent/` (`d:\Github\DMAI\agent\docs\manual` does not exist; the corpus is at `d:\Github\DMAI\docs\manual`). Any fallback must account for CWD or repo-root resolution.

## Open Questions

- Should bare `uv run python -m dmai_agent.rag.ingest` auto-ingest `docs/manual` using `Settings.manual_dir`, or should it remain explicit (`--manual-dir`) with only `quickstart.md` updated?
