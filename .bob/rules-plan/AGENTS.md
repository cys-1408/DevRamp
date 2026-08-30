# AGENTS.md — Plan Mode

This file provides architectural constraints to consider when designing changes to this repository.

---

## Hidden Coupling

- **`frontend/src/types.ts` and `backend/models.py` are manually synced** — there is no codegen or shared schema. Changing a Pydantic model without updating the TS types will silently break the frontend at runtime.
- **`AnalysisPipeline` wires all five analyzers in `__init__()`** — adding a new analyzer requires three changes: create the module in `backend/analyzers/`, add a Pydantic result model to `backend/models.py`, and register + call it in both `run()` and `stream()` in `backend/pipeline.py`.
- **The fixed SSE event order (`repo_overview → architecture → dependencies → documentation → roadmap`) is baked into both ends.** The frontend `useAnalysis` hook advances its `stageOrder` array by index — reordering SSE events will misalign the progress UI without a frontend change.
- **`LLMClient` is constructed once inside `AnalysisPipeline.__init__()`**, shared across all analyzer instances. Changing LLM config requires restarting the server — there is no hot-reload of credentials.

## Architectural Constraints

- **All analyzer methods are synchronous** (not async). `pipeline.stream()` wraps them with `asyncio.to_thread()` to avoid blocking the event loop. Any new analyzer must also be synchronous — do not add `async def analyze()`.
- **`pipeline.stream()` never raises** — it catches all exceptions and yields an `AnalysisEvent(type="error", ...)` instead. This is intentional so the HTTP stream closes cleanly. Do not change this error boundary.
- **`POST /api/analyze/full` (sync JSON) must be kept** even after the SSE endpoint is the primary path — the backend test suite (`tests/test_phase2.py`, `tests/test_phase3.py`) depends on it via `TestClient`.
- **Vite dev server proxies `/api` to `localhost:8000`** (configured in `vite.config.ts`). This is the only CORS handling in dev — the backend's `CORSMiddleware` only allows `localhost:5173` and `localhost:3000`.

## Intentional Design Decisions (Don't "Fix")

- **`static` LLM provider produces deterministic fake output** — this is required for tests to pass without credentials. Do not replace it with real LLM calls in test paths.
- **`sample-repo/` is a real TypeScript/Express project** used as the live test fixture. It must remain structurally valid (runnable `tsc`, real `package.json`) for scanner tests to pass.
- **No database, no auth, no Docker** — this is a hackathon POC. Do not introduce these dependencies.
