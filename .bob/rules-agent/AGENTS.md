# AGENTS.md — Agent (Coding) Mode

This file provides guidance to agents when writing or modifying code in this repository.

---

## Non-Standard Patterns to Follow

- **New analyzer modules** must follow the pattern in `backend/analyzers/`: accept a `RepoContext`, return a Pydantic model defined in `backend/models.py`, and be registered in `AnalysisPipeline.__init__()` in `backend/pipeline.py`. Wiring is not automatic.
- **Blocking analyzer calls inside `pipeline.stream()`** must be wrapped with `asyncio.to_thread()` — the FastAPI event loop cannot be blocked. All five existing steps do this; maintain the pattern for any new step.
- **`AnalysisPipeline` is a singleton** instantiated once at module load in `backend/main.py` (`_pipeline = AnalysisPipeline()`). Do not instantiate it per-request.
- **SSE wire format is strict:** every event must be `data: <json>\n\n`. The `_sse_line()` helper in `backend/main.py` handles this — use it, don't hand-roll the format.
- **`AnalysisEvent.data` is `dict`, not a typed model.** Call `.model_dump()` on the result before assigning to `data` in `pipeline.stream()`.

## Custom Utilities / Required Calls

- **`tempfile.mkdtemp()` + `shutil.rmtree` in `try/finally`** — mandatory for any test needing a temp directory. `pytest tmp_path` is broken on this machine.
- **`from starlette.testclient import TestClient`** — the only correct import for backend tests.
- **`npm install` in `frontend/`** — always pass `cwd: "frontend"` to the tool; never use `cd frontend; npm install` in PowerShell (path-doubling bug).

## File Constraints

- **`frontend/src/types.ts`** must be updated whenever `backend/models.py` changes. The two files are manually kept in sync — there is no codegen.
- **`sample-repo/`** must not be modified. It is the live test fixture for all backend analyzer tests.
- **`IGNORED_DIRS`** in `backend/analyzers/repo_scanner.py` is the only place to add scan-skipped directories.
- **Do not add `@vitest/jsdom` to `frontend/package.json`** — it does not exist on npm. The jsdom environment is activated via `environment: 'jsdom'` in `vite.config.ts`.
