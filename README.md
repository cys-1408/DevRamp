# DevRamp

DevRamp analyzes a local software repository and streams a progressive developer
onboarding experience to a React UI — architecture overview, dependency map,
documentation assessment, and a personalized learning roadmap, delivered as each
analysis module completes.

---

## Requirements

| Dependency | Version |
|---|---|
| Python | 3.11+ (3.14 confirmed working) |
| Node.js | 18+ (24 confirmed working) |
| npm | 9+ (11 confirmed working) |

---

## Quick Start

### 1. Clone and set up the backend

```bash
# From the repo root
pip install -r backend/requirements.txt
```

*(Optional)* Copy `.env.example` and configure an LLM provider. Without one,
the analyzers run in deterministic static mode — all features work, responses
are heuristic-based rather than LLM-generated.

```bash
cp backend/.env.example backend/.env
# Edit backend/.env and set LLM_PROVIDER and API keys
```

### 2. Start the FastAPI backend

```bash
python -m uvicorn backend.main:app --reload --port 8000
```

The API is now available at `http://localhost:8000`.  
API docs: `http://localhost:8000/docs`

### 3. Install and start the frontend

```bash
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173** in your browser.

### 4. Analyze a repository

Type an absolute or relative path to any local repository (e.g. `./sample-repo`
or `C:\Users\you\projects\myapp`) and click **Analyze Repository**.

Five result cards appear progressively as each analysis module completes:

1. **Repository Overview** — languages, entry points, important files, README preview
2. **Architecture** — app type, detected pattern, key modules, request flow
3. **Dependencies** — runtime/dev deps, internal module relationships, dependency patterns
4. **Documentation** — available docs, strengths, gaps, improvement recommendations
5. **Onboarding Roadmap** — ordered learning steps and a safe first-contribution suggestion

---

## Running Tests

### Backend (194 tests)

```bash
# From the repo root
python -m pytest tests/ -v
```

Run a single test:

```bash
python -m pytest tests/test_phase1.py::TestRepositoryScanner::test_language_detection -v
```

### Frontend (33 tests)

```bash
cd frontend
npm test
```

---

## Project Structure

```
DevRamp/
├── backend/
│   ├── main.py               # FastAPI app — POST /api/analyze (SSE), POST /api/analyze/full (JSON)
│   ├── pipeline.py           # AnalysisPipeline — run(), stream()
│   ├── llm_client.py         # LLMClient — watsonx | openai | anthropic | static
│   ├── models.py             # All Pydantic types
│   ├── requirements.txt
│   ├── .env.example          # LLM provider config template
│   └── analyzers/
│       ├── repo_scanner.py   # RepositoryScanner — file tree, languages, manifests
│       ├── architecture.py   # ArchitectureAnalyzer
│       ├── dependencies.py   # DependencyAnalyzer
│       ├── documentation.py  # DocumentationAnalyzer
│       └── roadmap.py        # RoadmapGenerator
├── frontend/
│   ├── src/
│   │   ├── App.tsx                  # Main layout + progressive card rendering
│   │   ├── types.ts                 # TypeScript types mirroring backend models
│   │   ├── hooks/useAnalysis.ts     # fetch() + ReadableStream SSE hook
│   │   ├── components/
│   │   │   ├── RepoInput.tsx
│   │   │   ├── ProgressBar.tsx
│   │   │   ├── ErrorBanner.tsx
│   │   │   └── cards/              # One card component per analysis module
│   │   └── test/App.test.tsx       # 33 frontend tests
│   ├── vite.config.ts              # Proxies /api → localhost:8000
│   └── package.json
├── tests/                          # Backend test suite (194 tests)
│   ├── test_phase1.py
│   ├── test_phase2.py
│   └── test_phase3.py
├── sample-repo/                    # TypeScript/Express "TaskFlow" demo repo
├── docs/
│   ├── architecture.md
│   └── implementation-plan.md
└── AGENTS.md
```

---

## API Reference

### `GET /api/health`
Returns `{"status": "ok"}` — liveness probe.

### `POST /api/analyze`
**Primary endpoint.** Streams analysis results as Server-Sent Events.

Request body:
```json
{ "repo_path": "/path/to/repository" }
```

Response: `text/event-stream`

Each event:
```
data: {"type":"repo_overview","status":"complete","data":{...}}

data: {"type":"architecture","status":"complete","data":{...}}

data: {"type":"dependencies","status":"complete","data":{...}}

data: {"type":"documentation","status":"complete","data":{...}}

data: {"type":"roadmap","status":"complete","data":{...}}
```

Error event:
```
data: {"type":"error","status":"error","data":{"message":"..."}}
```

> **Note:** The frontend uses `fetch()` + `ReadableStream`, not the native
> `EventSource` API, because `EventSource` is GET-only and cannot send a JSON
> request body.

### `POST /api/analyze/full`
Synchronous JSON endpoint — returns the complete `FullAnalysisResult` object
in a single response. Used by the backend test suite.

---

## LLM Configuration

DevRamp runs **fully without any LLM credentials** in deterministic static mode.
All analysis results, recommendations, and the onboarding roadmap are produced
from file-structure heuristics and the repository contents themselves.

To enable AI enrichment of the natural-language fields, configure IBM
watsonx.ai (the preferred provider) or one of the other supported providers.

### Default mode (no credentials required)

```env
LLM_PROVIDER=static
```

This is the default. Every analyzer returns a complete, useful result.

### Optional: IBM watsonx.ai (preferred)

1. Install the optional dependency:

   ```bash
   pip install -r backend/requirements-llm.txt
   ```

   The base `backend/requirements.txt` does NOT include `ibm-watsonx-ai` so the
   default install stays small and credential-free.

2. Configure `backend/.env`:

   ```env
   LLM_PROVIDER=watsonx
   WATSONX_API_KEY=your_api_key
   WATSONX_PROJECT_ID=your_project_id
   WATSONX_URL=https://us-south.ml.cloud.ibm.com
   WATSONX_MODEL_ID=ibm/granite-13b-instruct-v2
   ```

3. Restart the backend. The same five SSE events fire, but the natural-language
   fields (module descriptions, flow summary, documentation recommendations,
   roadmap descriptions, first-contribution suggestion) are now generated by
   the model with the repository contents as context.

### Other providers

| `LLM_PROVIDER` | Required env vars | Install |
|---|---|---|
| `static` (default) | None | None |
| `watsonx` | `WATSONX_API_KEY`, `WATSONX_PROJECT_ID`, `WATSONX_URL` | `pip install ibm-watsonx-ai` |
| `openai` | `OPENAI_API_KEY` | `pip install openai` |
| `anthropic` | `ANTHROPIC_API_KEY` | `pip install anthropic` |

### What gets AI-enriched

| Analyzer | AI-enriched field(s) |
|---|---|
| ArchitectureAnalyzer | `ModuleInfo.responsibility`, `flow_summary` |
| DocumentationAnalyzer | `recommendations` |
| RoadmapGenerator | `learning_steps[*].description`, `first_contribution`, `why_first_contribution` |
| DependencyAnalyzer | none (fully deterministic — parses manifests directly) |

All structured facts (file counts, languages, entry points, detected patterns,
external/dev dependencies, internal relationships, available docs, gaps, etc.)
remain **deterministic** regardless of provider — the LLM is only used for
human-readable narrative.

If watsonx credentials are missing, invalid, or the API raises an exception,
the analyzer silently falls back to its deterministic text. The string
`"__STATIC_FALLBACK__"` is an internal sentinel and never appears in any API
response.

---

## Demo Repository

`sample-repo/` is a TypeScript/Express "TaskFlow" REST API with controllers,
services, repositories, models, middleware, and intentional documentation gaps
— ideal for demonstrating all five analysis modules.
