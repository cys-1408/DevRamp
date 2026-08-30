"""
DevRamp FastAPI application — Phase 5.

Endpoints
---------
GET  /api/health       — liveness check
POST /api/analyze      — full analysis pipeline; returns text/event-stream (SSE)
POST /api/analyze/full — full analysis pipeline; returns FullAnalysisResult JSON
                         (kept for Phase 2 pipeline tests)

SSE event format
----------------
Each event is a JSON object sent as:

    data: <JSON>\\n\\n

where the JSON matches the AnalysisEvent schema:

    {"type": "repo_overview|architecture|…", "status": "complete|error", "data": {…}}

The frontend uses fetch() + ReadableStream to consume this stream
(NOT the native EventSource API, which only supports GET).
"""

from __future__ import annotations

import json
import logging

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

# Load .env BEFORE any backend module that reads environment variables.
# LLMClient reads LLM_PROVIDER at __init__ time (not module-import time),
# so this must run before AnalysisPipeline() is instantiated below.
load_dotenv(dotenv_path="backend/.env", override=False)

from backend.models import AnalyzeRequest, FullAnalysisResult
from backend.pipeline import AnalysisPipeline

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s — %(message)s",
)
logger = logging.getLogger("devramp")

# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------
app = FastAPI(
    title="DevRamp API",
    description="Developer onboarding analysis API.",
    version="0.5.0",
)

# CORS — open for local frontend development.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",   # Vite default
        "http://localhost:3000",   # CRA / other common ports
        "http://127.0.0.1:5173",
        "http://127.0.0.1:3000",
    ],
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

_pipeline = AnalysisPipeline()


# ---------------------------------------------------------------------------
# SSE helpers
# ---------------------------------------------------------------------------

def _sse_line(event_json: str) -> str:
    """Wrap a JSON string in the SSE wire format: ``data: <json>\\n\\n``."""
    return f"data: {event_json}\n\n"


async def _event_generator(repo_path: str):
    """
    Async generator that produces SSE-formatted strings by driving the
    pipeline's async stream generator.
    """
    async for event in _pipeline.stream(repo_path):
        payload = json.dumps(event.model_dump())
        yield _sse_line(payload)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/api/health")
def health() -> dict:
    """Liveness probe — confirms the backend is running."""
    return {"status": "ok"}


@app.post("/api/analyze")
async def analyze(request: Request) -> StreamingResponse:
    """
    Run the full DevRamp analysis pipeline on a local repository and
    stream the results as Server-Sent Events.

    Request body (JSON)
    -------------------
    repo_path : str
        Absolute or relative path to the local repository directory.

    Response
    --------
    Content-Type: text/event-stream

    Five SSE events are emitted in order:
        repo_overview → architecture → dependencies → documentation → roadmap

    Each event has the shape:
        data: {"type": "…", "status": "complete", "data": {…}}

    On error a single event is emitted:
        data: {"type": "error", "status": "error", "data": {"message": "…"}}

    Frontend compatibility note
    ---------------------------
    The native browser EventSource API only supports GET requests and
    therefore cannot send a JSON body.  The React frontend will use
    fetch() + ReadableStream to consume this SSE endpoint.
    """
    body = await request.json()
    repo_path: str = body.get("repo_path", "").strip()

    logger.info("SSE analyze request for path: %r", repo_path)

    return StreamingResponse(
        _event_generator(repo_path),
        media_type="text/event-stream",
        headers={
            # Prevent proxies / nginx from buffering the stream.
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


@app.post("/api/analyze/full", response_model=FullAnalysisResult)
def analyze_full(request: AnalyzeRequest) -> FullAnalysisResult:
    """
    Synchronous JSON endpoint — returns the complete FullAnalysisResult
    in a single response.

    Used internally by the Phase 2 pipeline tests.
    The primary demo endpoint is POST /api/analyze (SSE).
    """
    from fastapi import HTTPException

    logger.info("Full JSON analyze request for path: %r", request.repo_path)
    try:
        return _pipeline.run(request.repo_path)
    except ValueError as exc:
        logger.warning("Invalid repo path: %s", exc)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Unexpected error during full analysis")
        raise HTTPException(
            status_code=500,
            detail="An unexpected error occurred during analysis.",
        ) from exc
