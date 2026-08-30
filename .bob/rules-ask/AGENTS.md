# AGENTS.md — Ask Mode

This file provides context for answering questions about this repository.

---

## Counterintuitive Organization

- **Two separate test suites** that must be run with different commands: `python -m pytest tests/ -v` (backend, from repo root) and `npm test` (frontend, from `frontend/` dir).
- **`POST /api/analyze` is the SSE endpoint; `POST /api/analyze/full` returns JSON.** The JSON endpoint exists solely for backend pipeline tests — the actual demo uses SSE.
- **Frontend never uses the native `EventSource` API.** It uses `fetch()` + `ReadableStream` because `EventSource` is GET-only. This is architecturally intentional, not a workaround to remove.
- **`frontend/src/test/` is a single directory** — all frontend tests live in `App.test.tsx`. Test files are NOT co-located with their source components.
- **`backend/pipeline.py` has three entry points** with overlapping concerns: `run_phase1()` (Phase 1 compat), `run()` (sync full, used by `/api/analyze/full`), `stream()` (async, used by `/api/analyze`). `run()` and `stream()` do the same work differently.

## Documentation Reliability

- **`docs/implementation-plan.md`** tracks phase completion status — check it to know what is and isn't built yet.
- **`docs/architecture.md`** reflects through Phase 3. Phase 4 (frontend) may not yet be documented there.
- **`backend/.env.example`** shows all supported `LLM_PROVIDER` values (`watsonx`, `openai`, `anthropic`, `static`). The default with no `.env` is `static` (no LLM calls, deterministic output).

## Key Constraints to Know

- Python 3.14 is in use — `pydantic>=2.11.0` is mandatory (pydantic-core 2.27.2 has no 3.14 wheel).
- `pytest tmp_path` fixture fails with PermissionError on this machine — all temp dirs use `tempfile.mkdtemp()`.
