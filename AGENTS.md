# AGENTS.md

This file provides guidance to agents when working with code in this repository.

---

## Commands

| Task | Command |
|---|---|
| Install backend deps | `pip install -r backend/requirements.txt` |
| Run backend (dev) | `python -m uvicorn backend.main:app --reload --port 8000` |
| Run all backend tests | `python -m pytest tests/ -v` |
| Run single backend test | `python -m pytest tests/test_phase1.py::TestRepositoryScanner::test_language_detection -v` |
| Install frontend deps | `npm install` (run from `frontend/` using `cwd` param — NOT `cd frontend; npm install`) |
| Run frontend tests | `npm test` (from `frontend/`) |
| Run frontend dev | `npm run dev` (from `frontend/`) |

---

## Critical Gotchas

- **Python 3.14 in use.** `pydantic>=2.11.0` is required — older pydantic-core has no 3.14 wheel and source build fails.
- **`pytest tmp_path` fixture is broken** on this machine (PermissionError from stale temp dir). Always use `tempfile.mkdtemp()` + `shutil.rmtree` in `try/finally`.
- **Test client:** `from starlette.testclient import TestClient` — not `fastapi.testclient` (deprecated with `httpx2`).
- **`npm install` from `frontend/`:** use the `cwd` parameter in tool calls (e.g. `cwd: "frontend"`). PowerShell `cd frontend; npm install` causes path-doubling.
- **`@vitest/jsdom` does not exist on npm.** The frontend uses `jsdom` (separate package); test environment is set via `environment: 'jsdom'` in `vite.config.ts`. Do not add `@vitest/jsdom` to `package.json`.
- **SSE endpoint (`POST /api/analyze`) must use `fetch()` + `ReadableStream`**, NOT the native `EventSource` API (which is GET-only and cannot send a JSON body).
- **All `os.walk` paths are normalised to forward slashes** in `RepositoryScanner._walk()`. Do not use `os.path.join` without normalising.

---

## Architecture

- **Backend entry point:** `backend/main.py` — FastAPI app with two endpoints: `POST /api/analyze` (SSE stream) and `POST /api/analyze/full` (sync JSON for tests).
- **Pipeline:** `backend/pipeline.py` — `run_phase1()` (scanner only), `run()` (sync full), `stream()` (async generator for SSE). Blocking analyzers are offloaded with `asyncio.to_thread()`.
- **LLM abstraction:** `backend/llm_client.py` — `LLM_PROVIDER` env var selects `watsonx | openai | anthropic | static`. Missing credentials silently fall back to `static`.
- **SSE event order (fixed):** `repo_overview → architecture → dependencies → documentation → roadmap`.
- **Frontend SSE hook:** `frontend/src/hooks/useAnalysis.ts` — maintains a running `sseBuffer` because one `ReadableStream` chunk may contain partial events.
- **Types must stay in sync:** `frontend/src/types.ts` mirrors `backend/models.py` exactly — update both when changing the schema.
- **`sample-repo/`** is the TypeScript/Express "TaskFlow" demo used as test input. Do not modify it.
- **`IGNORED_DIRS`** in `backend/analyzers/repo_scanner.py` is the single source of truth for directories to skip during scanning.

---

## Code Style

### Python (backend)
- `from __future__ import annotations` at the top of every file.
- Import order: stdlib → third-party → `backend.*` (no relative imports).
- All function signatures require type annotations.
- 4-space indent; double quotes for docstrings; single quotes for string literals.
- No linter configured — follow PEP 8.

### TypeScript (frontend)
- All types live in `frontend/src/types.ts` — do not scatter type definitions into component files.
- `satisfies` keyword used in tests for type-safe mock objects (e.g. `MOCK_OVERVIEW satisfies AnalysisResults['repo_overview']`).
- Tailwind CSS for all styling; no CSS modules or styled-components.
- No path aliases configured — use relative imports.

---

## Testing

### Backend
- Framework: pytest (synchronous; `pytest-asyncio` installed but pipeline tests use sync `TestClient`).
- Tests in `tests/` at repo root (not inside `backend/`).
- Use `starlette.testclient.TestClient`; never `from fastapi.testclient import TestClient`.

### Frontend
- Framework: Vitest + `@testing-library/react`.
- Test environment: `jsdom` (configured in `vite.config.ts`, not via a separate package).
- Setup file: `frontend/src/test/setup.ts` (imports `@testing-library/jest-dom`).
- Test files live under `frontend/src/test/` (not co-located with source).
- `global.fetch` is mocked via `vi.fn()` — use `makeSSEBody()` helper pattern from `App.test.tsx` for SSE tests.
