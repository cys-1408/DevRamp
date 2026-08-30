"""
Tests for Phase 3 of DevRamp — SSE streaming endpoint.

Covers:
1. POST /api/analyze returns Content-Type text/event-stream
2. A valid repository produces events in the exact order:
   repo_overview → architecture → dependencies → documentation → roadmap
3. Each event contains type, status, and data fields
4. repo_overview event contains actual scanner results
5. architecture event contains actual architecture results
6. dependencies event contains actual dependency results
7. documentation event contains actual documentation results
8. roadmap event contains actual roadmap results
9. Invalid repository path produces an error event (not HTTP 4xx)
10. Existing Phase 1 and Phase 2 tests continue to pass

Note on test client and SSE
---------------------------
starlette.testclient.TestClient collects the full response body
synchronously before returning.  For SSE that means the entire stream
(all five events) is received at once.  We parse the raw body text
to extract individual SSE events.  This is sufficient for verifying
event ordering and content; true progressive delivery is verified
manually with curl.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from backend.main import app

client = TestClient(app)

SAMPLE_REPO = str(Path(__file__).parent.parent / "sample-repo")
NONEXISTENT_REPO = "/nonexistent/path/devramp_xyz_phase3"

EXPECTED_EVENT_ORDER = [
    "repo_overview",
    "architecture",
    "dependencies",
    "documentation",
    "roadmap",
]


# ---------------------------------------------------------------------------
# SSE parsing helpers
# ---------------------------------------------------------------------------

def _parse_sse_events(body: str) -> list[dict]:
    """
    Parse a raw SSE response body into a list of event dicts.

    The SSE wire format produced by the backend is:

        data: <json>\\n\\n

    Each ``data:`` prefix is stripped, the JSON is decoded, and the
    resulting dict is appended to the returned list.
    """
    events: list[dict] = []
    for line in body.splitlines():
        line = line.strip()
        if line.startswith("data:"):
            json_part = line[len("data:"):].strip()
            if json_part:
                events.append(json.loads(json_part))
    return events


def _get_sse_events(repo_path: str) -> list[dict]:
    """POST /api/analyze and return the parsed SSE event list."""
    response = client.post(
        "/api/analyze",
        json={"repo_path": repo_path},
    )
    # Even though it's SSE the test client gives us the full body at once.
    return _parse_sse_events(response.text)


# ---------------------------------------------------------------------------
# Content-Type and HTTP status
# ---------------------------------------------------------------------------

class TestSseContentType:
    def test_returns_200(self):
        response = client.post("/api/analyze", json={"repo_path": SAMPLE_REPO})
        assert response.status_code == 200

    def test_content_type_is_event_stream(self):
        response = client.post("/api/analyze", json={"repo_path": SAMPLE_REPO})
        assert "text/event-stream" in response.headers["content-type"]

    def test_cache_control_is_no_cache(self):
        response = client.post("/api/analyze", json={"repo_path": SAMPLE_REPO})
        assert response.headers.get("cache-control") == "no-cache"


# ---------------------------------------------------------------------------
# Event ordering and structure
# ---------------------------------------------------------------------------

class TestSseEventOrdering:
    def test_exactly_five_events_for_valid_repo(self):
        events = _get_sse_events(SAMPLE_REPO)
        assert len(events) == 5

    def test_event_types_in_correct_order(self):
        events = _get_sse_events(SAMPLE_REPO)
        types = [e["type"] for e in events]
        assert types == EXPECTED_EVENT_ORDER

    def test_all_events_have_type_field(self):
        events = _get_sse_events(SAMPLE_REPO)
        for event in events:
            assert "type" in event, f"Missing 'type' in event: {event}"

    def test_all_events_have_status_field(self):
        events = _get_sse_events(SAMPLE_REPO)
        for event in events:
            assert "status" in event, f"Missing 'status' in event: {event}"

    def test_all_events_have_data_field(self):
        events = _get_sse_events(SAMPLE_REPO)
        for event in events:
            assert "data" in event, f"Missing 'data' in event: {event}"

    def test_all_success_events_have_complete_status(self):
        events = _get_sse_events(SAMPLE_REPO)
        for event in events:
            assert event["status"] == "complete", (
                f"Expected status 'complete', got {event['status']!r} "
                f"in event type={event['type']!r}"
            )

    def test_first_event_is_repo_overview(self):
        events = _get_sse_events(SAMPLE_REPO)
        assert events[0]["type"] == "repo_overview"

    def test_last_event_is_roadmap(self):
        events = _get_sse_events(SAMPLE_REPO)
        assert events[-1]["type"] == "roadmap"


# ---------------------------------------------------------------------------
# repo_overview event content
# ---------------------------------------------------------------------------

class TestSseRepoOverviewEvent:
    def _event(self):
        events = _get_sse_events(SAMPLE_REPO)
        return next(e for e in events if e["type"] == "repo_overview")

    def test_data_has_total_files(self):
        data = self._event()["data"]
        assert "total_files" in data
        assert data["total_files"] > 0

    def test_data_has_languages(self):
        data = self._event()["data"]
        assert "languages" in data
        assert "TypeScript" in data["languages"]

    def test_data_has_file_tree(self):
        data = self._event()["data"]
        assert "file_tree" in data
        assert len(data["file_tree"]) > 0

    def test_data_has_manifest_files(self):
        data = self._event()["data"]
        assert "manifest_files" in data
        assert any("package.json" in m for m in data["manifest_files"])

    def test_data_has_readme_snippet(self):
        data = self._event()["data"]
        assert "readme_snippet" in data
        assert data["readme_snippet"]  # non-empty


# ---------------------------------------------------------------------------
# architecture event content
# ---------------------------------------------------------------------------

class TestSseArchitectureEvent:
    def _event(self):
        events = _get_sse_events(SAMPLE_REPO)
        return next(e for e in events if e["type"] == "architecture")

    def test_data_has_app_type(self):
        data = self._event()["data"]
        assert "app_type" in data
        assert data["app_type"]

    def test_data_has_architecture_pattern(self):
        data = self._event()["data"]
        assert "architecture_pattern" in data
        assert data["architecture_pattern"]

    def test_architecture_pattern_detects_layers(self):
        data = self._event()["data"]
        pattern = data["architecture_pattern"].lower()
        assert "controller" in pattern or "service" in pattern

    def test_data_has_modules(self):
        data = self._event()["data"]
        assert "modules" in data
        assert len(data["modules"]) > 0

    def test_data_has_tech_stack(self):
        data = self._event()["data"]
        assert "tech_stack" in data
        assert any("typescript" in t.lower() for t in data["tech_stack"])

    def test_data_has_flow_summary(self):
        data = self._event()["data"]
        assert "flow_summary" in data
        assert len(data["flow_summary"]) > 10


# ---------------------------------------------------------------------------
# dependencies event content
# ---------------------------------------------------------------------------

class TestSseDependenciesEvent:
    def _event(self):
        events = _get_sse_events(SAMPLE_REPO)
        return next(e for e in events if e["type"] == "dependencies")

    def test_data_has_external_deps(self):
        data = self._event()["data"]
        assert "external_deps" in data
        assert len(data["external_deps"]) > 0

    def test_external_deps_includes_express(self):
        data = self._event()["data"]
        assert any("express" in d.lower() for d in data["external_deps"])

    def test_data_has_dev_deps(self):
        data = self._event()["data"]
        assert "dev_deps" in data
        assert any("typescript" in d.lower() for d in data["dev_deps"])

    def test_data_has_patterns_detected(self):
        data = self._event()["data"]
        assert "patterns_detected" in data
        assert len(data["patterns_detected"]) > 0

    def test_data_has_internal_relationships(self):
        data = self._event()["data"]
        assert "internal_relationships" in data


# ---------------------------------------------------------------------------
# documentation event content
# ---------------------------------------------------------------------------

class TestSseDocumentationEvent:
    def _event(self):
        events = _get_sse_events(SAMPLE_REPO)
        return next(e for e in events if e["type"] == "documentation")

    def test_data_has_available_docs(self):
        data = self._event()["data"]
        assert "available_docs" in data
        assert len(data["available_docs"]) > 0

    def test_readme_in_available_docs(self):
        data = self._event()["data"]
        assert any("README" in d.upper() for d in data["available_docs"])

    def test_data_has_setup_instructions_present_flag(self):
        data = self._event()["data"]
        assert "setup_instructions_present" in data
        assert data["setup_instructions_present"] is True

    def test_data_has_api_docs_present_flag(self):
        data = self._event()["data"]
        assert "api_docs_present" in data
        assert data["api_docs_present"] is True

    def test_data_has_gaps(self):
        data = self._event()["data"]
        assert "gaps" in data
        assert isinstance(data["gaps"], list)

    def test_data_has_recommendations(self):
        data = self._event()["data"]
        assert "recommendations" in data
        assert len(data["recommendations"]) > 0


# ---------------------------------------------------------------------------
# roadmap event content
# ---------------------------------------------------------------------------

class TestSseRoadmapEvent:
    def _event(self):
        events = _get_sse_events(SAMPLE_REPO)
        return next(e for e in events if e["type"] == "roadmap")

    def test_data_has_recommended_starting_point(self):
        data = self._event()["data"]
        assert "recommended_starting_point" in data
        assert len(data["recommended_starting_point"]) > 10

    def test_data_has_concepts_to_understand(self):
        data = self._event()["data"]
        assert "concepts_to_understand" in data
        assert len(data["concepts_to_understand"]) > 0

    def test_data_has_learning_steps(self):
        data = self._event()["data"]
        assert "learning_steps" in data
        assert len(data["learning_steps"]) >= 3

    def test_learning_steps_are_ordered(self):
        data = self._event()["data"]
        orders = [s["order"] for s in data["learning_steps"]]
        assert orders == list(range(1, len(orders) + 1))

    def test_data_has_first_contribution(self):
        data = self._event()["data"]
        assert "first_contribution" in data
        assert len(data["first_contribution"]) > 10

    def test_data_has_why_first_contribution(self):
        data = self._event()["data"]
        assert "why_first_contribution" in data
        assert len(data["why_first_contribution"]) > 10


# ---------------------------------------------------------------------------
# Error handling — invalid repository path produces SSE error event
# ---------------------------------------------------------------------------

class TestSseErrorHandling:
    def test_invalid_path_returns_200_not_400(self):
        """
        The SSE endpoint always returns 200 — errors are reported as
        SSE events, not HTTP status codes.  This is by design so the
        frontend can display the error message inline.
        """
        response = client.post(
            "/api/analyze",
            json={"repo_path": NONEXISTENT_REPO},
        )
        assert response.status_code == 200

    def test_invalid_path_content_type_still_event_stream(self):
        response = client.post(
            "/api/analyze",
            json={"repo_path": NONEXISTENT_REPO},
        )
        assert "text/event-stream" in response.headers["content-type"]

    def test_invalid_path_produces_single_error_event(self):
        events = _get_sse_events(NONEXISTENT_REPO)
        assert len(events) == 1
        assert events[0]["type"] == "error"

    def test_error_event_has_error_status(self):
        events = _get_sse_events(NONEXISTENT_REPO)
        assert events[0]["status"] == "error"

    def test_error_event_data_has_message(self):
        events = _get_sse_events(NONEXISTENT_REPO)
        assert "message" in events[0]["data"]

    def test_error_message_mentions_path(self):
        events = _get_sse_events(NONEXISTENT_REPO)
        message = events[0]["data"]["message"].lower()
        assert "exist" in message or "path" in message or "directory" in message

    def test_file_path_produces_error_event(self):
        """Passing a file (not a directory) should produce an error event."""
        import tempfile, shutil
        d = Path(tempfile.mkdtemp(prefix="dr_test_"))
        try:
            f = d / "README.md"
            f.write_text("hello")
            events = _get_sse_events(str(f))
            assert len(events) == 1
            assert events[0]["type"] == "error"
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_empty_repo_path_analyzes_cwd(self):
        """
        An empty string path resolves to the current working directory
        (Python Path('').resolve() == cwd) which is valid, so the pipeline
        succeeds and returns five events rather than an error.
        """
        events = _get_sse_events("")
        # The cwd is a valid directory, so we expect the full stream.
        event_types = [e["type"] for e in events]
        # Either 5 success events (cwd is valid) or 1 error event (cwd is
        # somehow invalid) — both are acceptable, but no partial stream.
        assert len(events) in (5, 1)
        if len(events) == 1:
            assert events[0]["type"] == "error"
        else:
            assert event_types == EXPECTED_EVENT_ORDER
