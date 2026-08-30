# DevRamp — Implementation Plan

## Goal

Build a working, demo-ready MVP of DevRamp: a tool that analyzes a local
software repository and streams a progressive developer onboarding experience
to a polished React UI. No auth, no DB, no cloud infra.

## Tech Stack

| Layer | Technology | Reason |
|---|---|---|
| Backend language | Python 3.11+ | Rich file-system and AST tooling; easy LLM SDK integration |
| Backend framework | FastAPI | Native async, built-in SSE support, automatic OpenAPI docs |
| LLM SDK | `openai` + `anthropic` | Both wrapped behind a single thin client |
| Frontend language | TypeScript | Type safety for SSE event shapes |
| Frontend framework | React 18 + Vite | Fast DX, no boilerplate |
| Styling | Tailwind CSS + shadcn/ui | Fast to produce polished UI without custom CSS |
| HTTP client | Native `fetch` + `ReadableStream` | `EventSource` is GET-only; cannot POST JSON body |
| Python deps | `fastapi`, `uvicorn`, `python-dotenv`, `gitpython`, `openai`, `anthropic` | Minimal, all well-known |

---

## Folder Structure

```
devramp/
├── backend/
│   ├── main.py                  # FastAPI app, CORS, /api/analyze endpoint
│   ├── pipeline.py              # AnalysisPipeline orchestrator
│   ├── llm_client.py            # LLMClient — wraps openai / anthropic
│   ├── analyzers/
│   │   ├── __init__.py
│   │   ├── repo_scanner.py      # RepositoryScanner
│   │   ├── architecture.py      # ArchitectureAnalyzer
│   │   ├── dependencies.py      # DependencyAnalyzer
│   │   ├── documentation.py     # DocumentationAnalyzer
│   │   └── roadmap.py           # RoadmapGenerator
│   ├── models.py                # Pydantic models: RepoContext, ArchResult, etc.
│   ├── prompts/
│   │   ├── architecture.txt
│   │   ├── dependencies.txt
│   │   ├── documentation.txt
│   │   └── roadmap.txt
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── index.html
│   ├── vite.config.ts
│   ├── tailwind.config.ts
│   ├── tsconfig.json
│   ├── package.json
│   └── src/
│       ├── main.tsx
│       ├── App.tsx
│       ├── types.ts             # AnalysisEvent, all result types
│       ├── hooks/
│       │   └── useAnalysis.ts   # SSE connection + state machine
│       ├── components/
│       │   ├── RepoInput.tsx
│       │   ├── ProgressBar.tsx
│       │   ├── cards/
│       │   │   ├── RepoOverviewCard.tsx
│       │   │   ├── ArchitectureCard.tsx
│       │   │   ├── DependenciesCard.tsx
│       │   │   ├── DocumentationCard.tsx
│       │   │   └── RoadmapCard.tsx
│       │   └── ErrorBanner.tsx
│       └── lib/
│           └── utils.ts
├── sample-repo/                 # Small demo repository for the hackathon
│   └── (a simple Node/Python project to analyze)
├── docs/
│   ├── architecture.md
│   └── implementation-plan.md
├── AGENTS.md
└── README.md
```

---

## API Design

### `POST /api/analyze`

**Request body:**
```json
{ "repo_path": "/absolute/or/relative/path/to/project" }
```

**Response:** `text/event-stream` (Server-Sent Events)

Each event is a JSON string on the `data:` field:

```
data: {"type":"repo_overview","status":"complete","data":{...}}

data: {"type":"architecture","status":"complete","data":{...}}

data: {"type":"dependencies","status":"complete","data":{...}}

data: {"type":"documentation","status":"complete","data":{...}}

data: {"type":"roadmap","status":"complete","data":{...}}
```

On error:
```
data: {"type":"error","status":"error","data":{"message":"..."}}
```

### `GET /api/health`

Returns `{"status":"ok"}` — used by the frontend to check the backend is running.

---

## Pydantic Models (`models.py`)

```python
# Input
class AnalyzeRequest(BaseModel):
    repo_path: str

# Intermediate
class RepoContext(BaseModel):
    root_path: str
    file_tree: list[str]          # relative paths, gitignore-filtered
    languages: dict[str, int]     # {"Python": 42, "TypeScript": 18}
    manifest_files: list[str]     # package.json, pyproject.toml, etc.
    entry_points: list[str]
    readme_content: str
    doc_files: list[str]

# Result models (each becomes an SSE event's .data field)
class RepoOverviewResult(BaseModel):
    languages: dict[str, int]
    frameworks: list[str]
    important_files: list[str]
    total_files: int

class ArchResult(BaseModel):
    app_type: str
    entry_points: list[str]
    modules: list[ModuleInfo]     # {name, path, responsibility}
    flow_summary: str

class DepResult(BaseModel):
    external_deps: list[str]
    internal_relationships: list[str]
    patterns_detected: list[str]  # e.g. "Controller→Service→Repository"

class DocResult(BaseModel):
    available_docs: list[str]
    setup_instructions: str
    gaps: list[str]

class RoadmapResult(BaseModel):
    learn_first: list[str]
    modules_to_explore: list[str]
    learning_order: list[str]
    first_contribution: str

# SSE envelope
class AnalysisEvent(BaseModel):
    type: str
    status: str
    data: dict
```

---

## Implementation Phases

### Phase 1 — Backend scaffold + RepositoryScanner ✅
**Intent:** Get the backend running and prove it can walk a real repo.

**Todo:**
- [x] Create `backend/` with `requirements.txt`, `.env.example`
- [x] Implement `main.py`: FastAPI app, CORS for localhost, `GET /api/health`
- [x] Implement `models.py` with all Pydantic models
- [x] Implement `repo_scanner.py`: walk file tree (skip `.git`, `node_modules`, `__pycache__`), detect languages, find manifest files, find entry points, read README
- [x] Implement `POST /api/analyze` as a **blocking** endpoint that returns `RepoOverviewResult` as JSON (SSE comes in Phase 3)
- [x] Automated test suite: 34 tests covering health, valid repo, invalid path, scanner unit tests
- [x] Manual test: verified against `sample-repo/` and the DevRamp project root

**Expected outcome:** `curl -X POST localhost:8000/api/analyze -d '{"repo_path":"./sample-repo"}'` returns a valid `RepoOverviewResult` JSON object.

**Implementation notes (deviations from plan):**
- Endpoint returns `RepoOverviewResult` (not bare `RepoContext`) to give a cleaner, frontend-ready shape.
- `RepoContext` is preserved internally and will be passed between pipeline modules in Phase 2.
- `pydantic>=2.11.0` required (Python 3.14 has no prebuilt wheel for older pydantic-core).
- LLM provider note added to `.env.example`: IBM watsonx.ai is documented as the preferred provider for Phase 2+.
- Test client: `starlette.testclient.TestClient` (newer fastapi deprecates `fastapi.testclient` with old httpx).
- `tmp_path` pytest fixture unusable on this machine — tests use `tempfile.mkdtemp()` directly.

---

### Phase 2 — LLM client + Analysis modules ✅
**Intent:** Wire all four LLM-powered modules; test them individually.

**Todo:**
- [x] Implement `llm_client.py`: `LLMClient.complete(prompt, system)` switching on `LLM_PROVIDER` env var
- [x] Implement `architecture.py` — `ArchitectureAnalyzer.analyze(ctx: RepoContext) -> ArchResult`
- [x] Implement `dependencies.py` — `DependencyAnalyzer.analyze(ctx: RepoContext) -> DepResult`
- [x] Implement `documentation.py` — `DocumentationAnalyzer.analyze(ctx: RepoContext) -> DocResult`
- [x] Implement `roadmap.py` — `RoadmapGenerator.generate(ctx, arch, dep, doc) -> RoadmapResult`
- [x] Implement `pipeline.py` — `AnalysisPipeline.run(repo_path)` calls all five modules in order
- [x] Automated test suite: 57 new tests (91 total) — all pass
- [x] Verified `POST /api/analyze` against `sample-repo/` with no LLM credentials

**Expected outcome:** `POST /api/analyze` returns a `FullAnalysisResult` JSON object with five sections.

**Implementation notes (deviations from plan):**
- No `backend/prompts/` directory needed: all four analyzers are fully deterministic (file-structure heuristics). The LLM is an optional enrichment layer, not required for any output.
- IBM watsonx.ai is documented as the preferred provider in `backend/llm_client.py` and `.env.example`. The `LLM_PROVIDER=watsonx` path calls `ibm-watsonx-ai`; missing credentials fall back to static transparently.
- `prompts/` directory omitted — prompts are embedded in each analyzer when LLM enrichment is added in a future iteration.
- `models.py` significantly expanded: `ArchResult` gains `architecture_pattern` and `tech_stack`; `DepResult` gains `dev_deps`, typed `DependencyChain` objects, and `central_modules`; `DocResult` gains `strengths`, `setup_instructions_present`, `api_docs_present`, `recommendations`; `RoadmapResult` gains typed `RoadmapStep` list with `files_to_read`; new `FullAnalysisResult` wraps all five sections.
- Phase 1 tests updated: `TestAnalyzeEndpointValid` assertions now route through `data["repo_overview"]` since the endpoint returns `FullAnalysisResult`.

---

### Phase 3 — SSE streaming endpoint ✅
**Intent:** Replace the blocking JSON response with a streaming SSE response that emits each result as it completes.

**Todo:**
- [x] Add `AnalysisPipeline.stream()` — async generator yielding `AnalysisEvent` objects
- [x] Each blocking module call wrapped in `asyncio.to_thread()` to avoid blocking the event loop
- [x] `POST /api/analyze` returns `StreamingResponse(media_type="text/event-stream")`
- [x] SSE wire format: `data: <json>\n\n` per event
- [x] Error handling: exceptions caught inside `stream()`, emitted as `{"type":"error","status":"error","data":{"message":"…"}}` events
- [x] `POST /api/analyze/full` added for synchronous JSON access (used by Phase 2 pipeline tests)
- [x] 47 new Phase 3 tests — 138 total, all passing
- [x] Verified live with PowerShell: 5 SSE events in correct order

**Expected outcome:** `POST /api/analyze` returns `text/event-stream` with five sequential events.

**Implementation notes:**
- `POST /api/analyze` does NOT use native `EventSource` protocol assumptions on the backend. The frontend must use `fetch()` + `ReadableStream` (not browser `EventSource`, which is GET-only and cannot send a JSON body). This is documented in `docs/architecture.md`.
- `pipeline.run()` (sync) is preserved for the pipeline unit tests and the `/api/analyze/full` endpoint.
- The `AnalysisEvent.data` field is a `dict` — `model.model_dump()` serializes each result model to a dict before placing it in the event envelope.
- Anti-buffering headers (`Cache-Control: no-cache`, `X-Accel-Buffering: no`) are set on the `StreamingResponse` for nginx/proxy compatibility.

---

### Phase 4 — Frontend scaffold + SSE hook ✅
**Intent:** Get the React app running, connected to the SSE stream, with polished cards.

**Todo:**
- [x] Scaffold `frontend/` with Vite + React + TypeScript + Tailwind (no shadcn/ui — not needed)
- [x] Define `types.ts` matching all backend Pydantic models exactly
- [x] Implement `useAnalysis.ts` hook: `fetch()` + `ReadableStream` (NOT `EventSource`), running SSE buffer, per-stage state machine, expose `{ events, results, stages, status, error, start }`
- [x] Implement `RepoInput.tsx`: form with text input + Analyze button, disabled/loading states
- [x] Implement `ProgressBar.tsx`: 5-step progress indicator with waiting/analyzing/complete/error icons and `aria-valuenow`
- [x] Implement `ErrorBanner.tsx`: red alert banner for error events
- [x] Implement all five result cards: `RepoOverviewCard`, `ArchitectureCard`, `DependenciesCard`, `DocumentationCard`, `RoadmapCard`
- [x] Frontend test suite: 33 tests (SSE parsing, component rendering, hook state machine)
- [x] `npm install` and `npm test` pass (33/33)
- [x] Backend tests still pass (138/138)
- [x] Manual verification: progressive card appearance, error handling, SSE via fetch+ReadableStream confirmed

**Expected outcome:** Typing a repo path and clicking Analyze shows five result cards appearing progressively in the browser.

**Implementation notes (deviations from plan):**
- `shadcn/ui` was not used — plain Tailwind CSS is sufficient and avoids extra install complexity.
- `useAnalysis.ts` uses `fetch()` + `ReadableStream` (not `EventSource`) — documented in architecture and AGENTS.md.
- Phase 5 card polish was incorporated into Phase 4 — cards are visually complete, not raw JSON.
- Frontend test files live in `frontend/src/test/` (not co-located with source) for simplicity.
- `@vitest/jsdom` does not exist on npm — removed from `package.json`; jsdom environment configured via `environment: 'jsdom'` in `vite.config.ts`.

---

### Phase 5 — IBM watsonx.ai AI enrichment ✅
**Intent:** Activate the existing LLMClient abstraction so IBM watsonx.ai can
enrich natural-language fields while the app remains fully functional without
any LLM credentials. Deterministic analysis stays the source of truth.

**Todo:**
- [x] Fix `LLMClient` provider initialization to be deferred to `__init__()` so `load_dotenv()` runs first
- [x] `backend/prompt_loader.py` + `backend/prompts/*.txt` — separate prompt files per enrichment task
- [x] `ArchitectureAnalyzer`: AI-enriches `ModuleInfo.responsibility` and `ArchResult.flow_summary`
- [x] `DocumentationAnalyzer`: AI-enriches `DocResult.recommendations`
- [x] `RoadmapGenerator`: AI-enriches `RoadmapStep.description`, `first_contribution`, `why_first_contribution`
- [x] `DependencyAnalyzer` stays fully deterministic (no LLM call)
- [x] All analyzer LLM calls exception-guarded; deterministic result is the fallback
- [x] `is_llm_response()` guards every LLM site — `"__STATIC_FALLBACK__"` never reaches the frontend
- [x] `backend/requirements-llm.txt` — optional `ibm-watsonx-ai` dep
- [x] `backend/.env.example` — documents `WATSONX_API_KEY`, `WATSONX_PROJECT_ID`, `WATSONX_URL`, `WATSONX_MODEL_ID`
- [x] 56 new tests — backend total: **194/194 passing** (frontend **33/33**)
- [x] Total combined: **227/227 tests passing**
- [x] Static fallback verified manually (no credentials → deterministic output, no `__STATIC_FALLBACK__` leakage)
- [x] Live watsonx verification: not performed (no IBM credentials available in environment)

**AI-enriched fields:**
| Analyzer | Field |
|---|---|
| `ArchitectureAnalyzer` | `ModuleInfo.responsibility` |
| `ArchitectureAnalyzer` | `flow_summary` |
| `DocumentationAnalyzer` | `recommendations` |
| `RoadmapGenerator` | `learning_steps[*].description` |
| `RoadmapGenerator` | `first_contribution` |
| `RoadmapGenerator` | `why_first_contribution` |

**Always-deterministic fields:** `app_type`, `architecture_pattern`, `tech_stack`,
`entry_points`, `available_docs`, `setup_instructions_present`, `api_docs_present`,
`gaps`, `strengths`, `external_deps`, `dev_deps`, `internal_relationships`,
`patterns_detected`, `central_modules`, `file_tree`, `languages`, `manifest_files`,
all file counts, `total_files`, `recommended_starting_point`, `concepts_to_understand`,
`learning_order`, `modules_to_explore`, `files_to_read`.

**Why DependencyAnalyzer stays deterministic:** Parses manifest files directly
(`package.json`, `pyproject.toml`, etc.) and detects patterns from directory
names. An LLM call would add latency with no accuracy benefit, and several test
assertions check for exact string values (e.g. `"express" in dep_names`) that
an LLM response might not reproduce.

**Prompt security:** Every prompt includes an explicit untrusted-source
disclaimer and instructs the model to base conclusions only on supplied
repository evidence and to never invent files, modules, or dependencies. See
`backend/prompts/*.txt`.

**Note on visual polish:** The original "Phase 5 — Polished UI cards" was
absorbed into Phase 4. This Phase 5 entry covers the IBM watsonx.ai
enrichment work that was previously open.

---

### Phase 6 — Sample repo + README ✅
**Intent:** Ensure the demo is reproducible by anyone who clones DevRamp.

**Todo:**
- [x] `sample-repo/` — TypeScript/Express "TaskFlow" REST API with controllers, services, repositories, models, middleware, and intentional documentation gaps
- [x] `README.md` — complete setup instructions for backend and frontend, API reference, LLM config table
- [x] `AGENTS.md` — updated with all project-specific commands and conventions
- [x] `docs/architecture.md` — updated with Phase 4 frontend details

---

## MVP Scope (Minimum Compelling Demo)

The absolute minimum that still produces a compelling 3-minute demo:

| Must have | Nice to have (post-demo) |
|---|---|
| RepositoryScanner (no LLM) | Dark mode toggle |
| ArchitectureAnalyzer (LLM) | Repo history / git log analysis |
| RoadmapGenerator (LLM) | File content preview on click |
| SSE streaming (progressive reveal) | Caching analysis results |
| Polished cards for all 5 sections | Export to PDF / Markdown |
| Sample repo ready to analyze | Multi-repo comparison |

If time is extremely tight, DependencyAnalyzer and DocumentationAnalyzer can
return simplified static output (parsed from manifest files without LLM) and
still make the demo compelling.

---

## Risks and Things to Avoid

| Risk | Mitigation |
|---|---|
| LLM latency kills the demo | Show progress skeleton immediately; progressive SSE hides wait time |
| LLM returns malformed JSON | Wrap all LLM calls in a retry with a `json.loads` guard; fall back to a structured error message |
| Large repo overwhelms the prompt | Truncate file tree to top 100 files and snippets to 200 lines before sending to LLM |
| `EventSource` doesn't support POST | Use `fetch` with `ReadableStream` on the frontend instead of native `EventSource` |
| CORS issues during dev | FastAPI CORS middleware open for `localhost:5173` |

**Features to actively avoid:**
- Authentication or user sessions
- A database or any persistent storage
- Parallel module execution (adds complexity, risks rate-limit errors)
- WebSocket (SSE is simpler and sufficient)
- Docker / containerization for the hackathon (adds setup friction)
- Any cloud deployment during the hackathon
