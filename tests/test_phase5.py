"""
Tests for Phase 5 of DevRamp — IBM watsonx.ai LLM enrichment.

Covers:
1.  LLMClient.is_llm_response() sentinel detection
2.  LLMClient provider selection (lazy, at __init__ time)
3.  LLMClient static fallback behavior
4.  LLMClient watsonx path (SDK not installed → falls back to static)
5.  LLMClient exception handling (any error → falls back to static)
6.  ArchitectureAnalyzer: LLM enrichment of flow_summary
7.  ArchitectureAnalyzer: LLM enrichment of module responsibilities
8.  ArchitectureAnalyzer: deterministic fallback when LLM unavailable
9.  ArchitectureAnalyzer: structured fields remain deterministic
10. DocumentationAnalyzer: LLM enrichment of recommendations
11. DocumentationAnalyzer: deterministic fallback when LLM unavailable
12. DocumentationAnalyzer: structured fields remain deterministic
13. RoadmapGenerator: LLM enrichment of step descriptions
14. RoadmapGenerator: LLM enrichment of first_contribution
15. RoadmapGenerator: deterministic fallback when LLM unavailable
16. RoadmapGenerator: structured fields remain deterministic
17. No __STATIC_FALLBACK__ sentinel reaches the final result models
18. Full pipeline: works with LLM_PROVIDER=static
19. Full pipeline: LLM enrichment path (mocked LLM returns real text)
20. prompt_loader: loads and fills templates correctly

All tests mock the LLM.  No real API calls are made.
No API keys are required.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch, PropertyMock

import pytest

from backend.analyzers.architecture import ArchitectureAnalyzer
from backend.analyzers.dependencies import DependencyAnalyzer
from backend.analyzers.documentation import DocumentationAnalyzer
from backend.analyzers.repo_scanner import RepositoryScanner
from backend.analyzers.roadmap import RoadmapGenerator
from backend.llm_client import LLMClient, is_llm_response, _STATIC_SENTINEL
from backend.pipeline import AnalysisPipeline
from backend.prompt_loader import load_prompt

# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

SAMPLE_REPO = str(Path(__file__).parent.parent / "sample-repo")


def _scan(path: str):
    return RepositoryScanner().scan(path)


def _make_mock_llm(return_value: str) -> LLMClient:
    """Return a LLMClient whose complete() always returns *return_value*."""
    mock = MagicMock(spec=LLMClient)
    mock.complete.return_value = return_value
    return mock


# ---------------------------------------------------------------------------
# 1. is_llm_response() helper
# ---------------------------------------------------------------------------

class TestIsLlmResponse:
    def test_sentinel_returns_false(self):
        assert not is_llm_response(_STATIC_SENTINEL)

    def test_empty_string_returns_false(self):
        assert not is_llm_response("")

    def test_whitespace_only_returns_false(self):
        assert not is_llm_response("   \n  ")

    def test_real_text_returns_true(self):
        assert is_llm_response("This module handles HTTP requests.")

    def test_sentinel_with_whitespace_returns_false(self):
        assert not is_llm_response(f"  {_STATIC_SENTINEL}  ")

    def test_short_text_returns_true(self):
        # Even a single word is a valid LLM response
        assert is_llm_response("text")


# ---------------------------------------------------------------------------
# 2 & 3. LLMClient provider selection and static fallback
# ---------------------------------------------------------------------------

class TestLLMClientProviderSelection:
    def test_default_provider_is_static(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("LLM_PROVIDER", None)
            client = LLMClient()
            assert client._provider == "static"

    def test_provider_read_at_init_not_import_time(self):
        """Provider is read from env at __init__, not at module import."""
        with patch.dict(os.environ, {"LLM_PROVIDER": "openai"}):
            client = LLMClient()
            assert client._provider == "openai"

    def test_watsonx_provider_set(self):
        with patch.dict(os.environ, {"LLM_PROVIDER": "watsonx"}):
            client = LLMClient()
            assert client._provider == "watsonx"

    def test_provider_case_insensitive(self):
        with patch.dict(os.environ, {"LLM_PROVIDER": "STATIC"}):
            client = LLMClient()
            assert client._provider == "static"

    def test_static_complete_returns_sentinel(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("LLM_PROVIDER", None)
            client = LLMClient()
            result = client.complete("test prompt")
            assert result == _STATIC_SENTINEL

    def test_sentinel_not_is_llm_response(self):
        """The static sentinel should never pass the is_llm_response guard."""
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("LLM_PROVIDER", None)
            client = LLMClient()
            result = client.complete("anything")
            assert not is_llm_response(result)


# ---------------------------------------------------------------------------
# 4. LLMClient watsonx path — SDK not installed
# ---------------------------------------------------------------------------

class TestLLMClientWatsonxFallback:
    def test_watsonx_sdk_missing_falls_back_to_static(self):
        """If ibm-watsonx-ai is not installed, complete() falls back to static."""
        with patch.dict(os.environ, {
            "LLM_PROVIDER": "watsonx",
            "WATSONX_API_KEY": "fake-key",
            "WATSONX_PROJECT_ID": "fake-project",
        }):
            client = LLMClient()
            # Patch the import inside _call_watsonx to raise ImportError
            with patch.dict("sys.modules", {"ibm_watsonx_ai": None}):
                result = client.complete("test")
                assert result == _STATIC_SENTINEL

    def test_watsonx_missing_credentials_falls_back_to_static(self):
        """Missing WATSONX_API_KEY → RuntimeError → static fallback."""
        with patch.dict(os.environ, {"LLM_PROVIDER": "watsonx"}, clear=False):
            os.environ.pop("WATSONX_API_KEY", None)
            os.environ.pop("WATSONX_PROJECT_ID", None)
            client = LLMClient()
            result = client.complete("test")
            assert result == _STATIC_SENTINEL


# ---------------------------------------------------------------------------
# 5. LLMClient exception handling
# ---------------------------------------------------------------------------

class TestLLMClientExceptionHandling:
    def test_exception_during_llm_call_falls_back_to_static(self):
        """Any exception inside a provider call → static sentinel returned."""
        client = LLMClient()
        client._provider = "openai"  # force openai path
        with patch.object(LLMClient, "_call_openai", side_effect=RuntimeError("boom")):
            result = client.complete("test")
            assert result == _STATIC_SENTINEL


# ---------------------------------------------------------------------------
# 6 & 7. ArchitectureAnalyzer — LLM enrichment
# ---------------------------------------------------------------------------

class TestArchitectureAnalyzerLLMEnrichment:
    def test_flow_summary_enriched_when_llm_returns_text(self):
        llm_text = "Requests enter via Express routes, pass through auth middleware, hit controllers, then services, and finally repositories."
        mock_llm = _make_mock_llm(llm_text)
        analyzer = ArchitectureAnalyzer(llm=mock_llm)
        ctx = _scan(SAMPLE_REPO)
        result = analyzer.analyze(ctx)
        assert result.flow_summary == llm_text

    def test_module_responsibility_enriched_when_llm_returns_text(self):
        llm_text = "Handles incoming task HTTP requests and delegates to the task service."
        mock_llm = _make_mock_llm(llm_text)
        analyzer = ArchitectureAnalyzer(llm=mock_llm)
        ctx = _scan(SAMPLE_REPO)
        result = analyzer.analyze(ctx)
        # At least one module should have the enriched responsibility
        responsibilities = [m.responsibility for m in result.modules]
        assert any(llm_text in r for r in responsibilities)

    def test_llm_called_for_architecture_enrichment(self):
        mock_llm = _make_mock_llm("Some enriched description.")
        analyzer = ArchitectureAnalyzer(llm=mock_llm)
        ctx = _scan(SAMPLE_REPO)
        analyzer.analyze(ctx)
        assert mock_llm.complete.call_count >= 1


# ---------------------------------------------------------------------------
# 8. ArchitectureAnalyzer — deterministic fallback
# ---------------------------------------------------------------------------

class TestArchitectureAnalyzerDeterministicFallback:
    def test_uses_deterministic_flow_summary_when_llm_returns_sentinel(self):
        mock_llm = _make_mock_llm(_STATIC_SENTINEL)
        analyzer = ArchitectureAnalyzer(llm=mock_llm)
        ctx = _scan(SAMPLE_REPO)
        result = analyzer.analyze(ctx)
        # Should be the deterministic template string, not the sentinel
        assert result.flow_summary != _STATIC_SENTINEL
        assert len(result.flow_summary) > 10

    def test_uses_deterministic_responsibility_when_llm_returns_sentinel(self):
        mock_llm = _make_mock_llm(_STATIC_SENTINEL)
        analyzer = ArchitectureAnalyzer(llm=mock_llm)
        ctx = _scan(SAMPLE_REPO)
        result = analyzer.analyze(ctx)
        for module in result.modules:
            assert module.responsibility != _STATIC_SENTINEL
            assert module.responsibility  # non-empty

    def test_uses_deterministic_flow_summary_when_llm_raises(self):
        mock_llm = MagicMock(spec=LLMClient)
        mock_llm.complete.side_effect = RuntimeError("network error")
        analyzer = ArchitectureAnalyzer(llm=mock_llm)
        ctx = _scan(SAMPLE_REPO)
        result = analyzer.analyze(ctx)
        assert result.flow_summary
        assert result.flow_summary != _STATIC_SENTINEL


# ---------------------------------------------------------------------------
# 9. ArchitectureAnalyzer — structured fields remain deterministic
# ---------------------------------------------------------------------------

class TestArchitectureAnalyzerStructuredFieldsDeterministic:
    def test_app_type_not_from_llm(self):
        mock_llm = _make_mock_llm("REST API override attempt")
        analyzer = ArchitectureAnalyzer(llm=mock_llm)
        ctx = _scan(SAMPLE_REPO)
        result = analyzer.analyze(ctx)
        # app_type must still be detected deterministically
        assert "api" in result.app_type.lower() or "node" in result.app_type.lower()

    def test_architecture_pattern_not_from_llm(self):
        mock_llm = _make_mock_llm("Hexagonal Architecture override")
        analyzer = ArchitectureAnalyzer(llm=mock_llm)
        ctx = _scan(SAMPLE_REPO)
        result = analyzer.analyze(ctx)
        assert "controller" in result.architecture_pattern.lower() or \
               "service" in result.architecture_pattern.lower()

    def test_tech_stack_not_from_llm(self):
        mock_llm = _make_mock_llm("COBOL, Fortran")
        analyzer = ArchitectureAnalyzer(llm=mock_llm)
        ctx = _scan(SAMPLE_REPO)
        result = analyzer.analyze(ctx)
        assert any("typescript" in t.lower() or "TypeScript" in t for t in result.tech_stack)

    def test_entry_points_not_from_llm(self):
        mock_llm = _make_mock_llm("/invented/entry.ts")
        analyzer = ArchitectureAnalyzer(llm=mock_llm)
        ctx = _scan(SAMPLE_REPO)
        result = analyzer.analyze(ctx)
        # entry_points come directly from ctx, not LLM
        assert result.entry_points == ctx.entry_points


# ---------------------------------------------------------------------------
# 10. DocumentationAnalyzer — LLM enrichment
# ---------------------------------------------------------------------------

class TestDocumentationAnalyzerLLMEnrichment:
    def test_recommendations_enriched_when_llm_returns_numbered_list(self):
        llm_text = (
            "1. Add a Getting Started section to README with install steps.\n"
            "2. Create a CONTRIBUTING.md explaining the PR process.\n"
            "3. Add inline code examples to the API reference.\n"
        )
        mock_llm = _make_mock_llm(llm_text)
        analyzer = DocumentationAnalyzer(llm=mock_llm)
        ctx = _scan(SAMPLE_REPO)
        result = analyzer.analyze(ctx)
        assert len(result.recommendations) >= 3
        assert any("Getting Started" in r for r in result.recommendations)

    def test_llm_called_for_doc_enrichment(self):
        mock_llm = _make_mock_llm("1. Some recommendation.")
        analyzer = DocumentationAnalyzer(llm=mock_llm)
        ctx = _scan(SAMPLE_REPO)
        analyzer.analyze(ctx)
        assert mock_llm.complete.call_count >= 1


# ---------------------------------------------------------------------------
# 11. DocumentationAnalyzer — deterministic fallback
# ---------------------------------------------------------------------------

class TestDocumentationAnalyzerDeterministicFallback:
    def test_uses_deterministic_recommendations_when_llm_returns_sentinel(self):
        mock_llm = _make_mock_llm(_STATIC_SENTINEL)
        analyzer = DocumentationAnalyzer(llm=mock_llm)
        ctx = _scan(SAMPLE_REPO)
        result = analyzer.analyze(ctx)
        assert len(result.recommendations) > 0
        assert all(r != _STATIC_SENTINEL for r in result.recommendations)

    def test_uses_deterministic_recommendations_when_llm_raises(self):
        mock_llm = MagicMock(spec=LLMClient)
        mock_llm.complete.side_effect = RuntimeError("timeout")
        analyzer = DocumentationAnalyzer(llm=mock_llm)
        ctx = _scan(SAMPLE_REPO)
        result = analyzer.analyze(ctx)
        assert len(result.recommendations) > 0


# ---------------------------------------------------------------------------
# 12. DocumentationAnalyzer — structured fields remain deterministic
# ---------------------------------------------------------------------------

class TestDocumentationAnalyzerStructuredFieldsDeterministic:
    def test_available_docs_not_from_llm(self):
        mock_llm = _make_mock_llm("1. Invent a new README.")
        analyzer = DocumentationAnalyzer(llm=mock_llm)
        ctx = _scan(SAMPLE_REPO)
        result = analyzer.analyze(ctx)
        # Must include actual files from the repo
        assert any("README" in d.upper() for d in result.available_docs)

    def test_setup_instructions_present_is_deterministic(self):
        mock_llm = _make_mock_llm("1. Override setup flag.")
        analyzer = DocumentationAnalyzer(llm=mock_llm)
        ctx = _scan(SAMPLE_REPO)
        result = analyzer.analyze(ctx)
        assert isinstance(result.setup_instructions_present, bool)

    def test_api_docs_present_is_deterministic(self):
        mock_llm = _make_mock_llm("1. Override api docs flag.")
        analyzer = DocumentationAnalyzer(llm=mock_llm)
        ctx = _scan(SAMPLE_REPO)
        result = analyzer.analyze(ctx)
        assert isinstance(result.api_docs_present, bool)

    def test_gaps_list_is_deterministic(self):
        mock_llm = _make_mock_llm("1. Invented gap.")
        analyzer = DocumentationAnalyzer(llm=mock_llm)
        ctx = _scan(SAMPLE_REPO)
        result = analyzer.analyze(ctx)
        assert isinstance(result.gaps, list)


# ---------------------------------------------------------------------------
# 13 & 14. RoadmapGenerator — LLM enrichment
# ---------------------------------------------------------------------------

class TestRoadmapGeneratorLLMEnrichment:
    def _make_deps(self):
        return DependencyAnalyzer().analyze(_scan(SAMPLE_REPO))

    def _make_arch(self, llm):
        return ArchitectureAnalyzer(llm=llm).analyze(_scan(SAMPLE_REPO))

    def _make_doc(self, llm):
        return DocumentationAnalyzer(llm=llm).analyze(_scan(SAMPLE_REPO))

    def test_step_description_enriched_when_llm_returns_text(self):
        enriched_desc = "This step is crucial for understanding the Express routing layer and how middleware is applied."
        mock_llm = _make_mock_llm(enriched_desc)
        ctx = _scan(SAMPLE_REPO)
        arch = ArchitectureAnalyzer(llm=_make_mock_llm(_STATIC_SENTINEL)).analyze(ctx)
        dep = DependencyAnalyzer().analyze(ctx)
        doc = DocumentationAnalyzer(llm=_make_mock_llm(_STATIC_SENTINEL)).analyze(ctx)
        gen = RoadmapGenerator(llm=mock_llm)
        result = gen.generate(ctx, arch, dep, doc)
        descriptions = [s.description for s in result.learning_steps]
        assert any(enriched_desc in d for d in descriptions)

    def test_first_contribution_enriched_when_llm_returns_two_paragraphs(self):
        llm_response = (
            "Write a unit test for the TaskService to verify task creation logic.\n\n"
            "This is a great first contribution because it requires reading existing code "
            "without changing production behaviour."
        )
        mock_llm = _make_mock_llm(llm_response)
        ctx = _scan(SAMPLE_REPO)
        arch = ArchitectureAnalyzer(llm=_make_mock_llm(_STATIC_SENTINEL)).analyze(ctx)
        dep = DependencyAnalyzer().analyze(ctx)
        doc = DocumentationAnalyzer(llm=_make_mock_llm(_STATIC_SENTINEL)).analyze(ctx)
        gen = RoadmapGenerator(llm=mock_llm)
        result = gen.generate(ctx, arch, dep, doc)
        assert "TaskService" in result.first_contribution
        assert len(result.why_first_contribution) > 10


# ---------------------------------------------------------------------------
# 15. RoadmapGenerator — deterministic fallback
# ---------------------------------------------------------------------------

class TestRoadmapGeneratorDeterministicFallback:
    def test_uses_deterministic_steps_when_llm_returns_sentinel(self):
        mock_llm = _make_mock_llm(_STATIC_SENTINEL)
        ctx = _scan(SAMPLE_REPO)
        arch = ArchitectureAnalyzer(llm=mock_llm).analyze(ctx)
        dep = DependencyAnalyzer().analyze(ctx)
        doc = DocumentationAnalyzer(llm=mock_llm).analyze(ctx)
        gen = RoadmapGenerator(llm=mock_llm)
        result = gen.generate(ctx, arch, dep, doc)
        assert len(result.learning_steps) >= 3
        for step in result.learning_steps:
            assert step.description != _STATIC_SENTINEL
            assert step.description

    def test_uses_deterministic_first_contribution_when_llm_returns_sentinel(self):
        mock_llm = _make_mock_llm(_STATIC_SENTINEL)
        ctx = _scan(SAMPLE_REPO)
        arch = ArchitectureAnalyzer(llm=mock_llm).analyze(ctx)
        dep = DependencyAnalyzer().analyze(ctx)
        doc = DocumentationAnalyzer(llm=mock_llm).analyze(ctx)
        gen = RoadmapGenerator(llm=mock_llm)
        result = gen.generate(ctx, arch, dep, doc)
        assert result.first_contribution != _STATIC_SENTINEL
        assert len(result.first_contribution) > 10

    def test_uses_deterministic_result_when_llm_raises(self):
        mock_llm = MagicMock(spec=LLMClient)
        mock_llm.complete.side_effect = RuntimeError("server error")
        ctx = _scan(SAMPLE_REPO)
        arch = ArchitectureAnalyzer(llm=mock_llm).analyze(ctx)
        dep = DependencyAnalyzer().analyze(ctx)
        doc = DocumentationAnalyzer(llm=mock_llm).analyze(ctx)
        gen = RoadmapGenerator(llm=mock_llm)
        result = gen.generate(ctx, arch, dep, doc)
        assert len(result.learning_steps) >= 3


# ---------------------------------------------------------------------------
# 16. RoadmapGenerator — structured fields remain deterministic
# ---------------------------------------------------------------------------

class TestRoadmapGeneratorStructuredFieldsDeterministic:
    def test_learning_steps_order_is_sequential(self):
        mock_llm = _make_mock_llm("Enriched description text here for the step.")
        ctx = _scan(SAMPLE_REPO)
        arch = ArchitectureAnalyzer(llm=mock_llm).analyze(ctx)
        dep = DependencyAnalyzer().analyze(ctx)
        doc = DocumentationAnalyzer(llm=mock_llm).analyze(ctx)
        gen = RoadmapGenerator(llm=mock_llm)
        result = gen.generate(ctx, arch, dep, doc)
        orders = [s.order for s in result.learning_steps]
        assert orders == list(range(1, len(orders) + 1))

    def test_files_to_read_not_invented_by_llm(self):
        """LLM must not invent file paths — files_to_read come from deterministic analysis."""
        mock_llm = _make_mock_llm("/invented/llm/path.ts")
        ctx = _scan(SAMPLE_REPO)
        arch = ArchitectureAnalyzer(llm=mock_llm).analyze(ctx)
        dep = DependencyAnalyzer().analyze(ctx)
        doc = DocumentationAnalyzer(llm=mock_llm).analyze(ctx)
        gen = RoadmapGenerator(llm=mock_llm)
        result = gen.generate(ctx, arch, dep, doc)
        all_known = set(ctx.file_tree) | set(ctx.manifest_files) | set(ctx.doc_files)
        known_names = {Path(f).name for f in all_known}
        for step in result.learning_steps:
            for f in step.files_to_read:
                assert f in all_known or Path(f).name in known_names, \
                    f"LLM invented file path {f!r} appeared in files_to_read"

    def test_recommended_starting_point_non_empty(self):
        mock_llm = _make_mock_llm(_STATIC_SENTINEL)
        ctx = _scan(SAMPLE_REPO)
        arch = ArchitectureAnalyzer(llm=mock_llm).analyze(ctx)
        dep = DependencyAnalyzer().analyze(ctx)
        doc = DocumentationAnalyzer(llm=mock_llm).analyze(ctx)
        gen = RoadmapGenerator(llm=mock_llm)
        result = gen.generate(ctx, arch, dep, doc)
        assert result.recommended_starting_point
        assert len(result.recommended_starting_point) > 10


# ---------------------------------------------------------------------------
# 17. No __STATIC_FALLBACK__ sentinel reaches final result models
# ---------------------------------------------------------------------------

class TestNoSentinelInResults:
    """Ensure the sentinel string never appears in any user-facing field."""

    def _all_strings(self, obj) -> list[str]:
        """Recursively collect all string values from a Pydantic model/dict/list."""
        strings = []
        if isinstance(obj, str):
            strings.append(obj)
        elif isinstance(obj, dict):
            for v in obj.values():
                strings.extend(self._all_strings(v))
        elif isinstance(obj, list):
            for item in obj:
                strings.extend(self._all_strings(item))
        elif hasattr(obj, "__dict__"):
            for v in vars(obj).values():
                strings.extend(self._all_strings(v))
        return strings

    def test_no_sentinel_in_arch_result_static_mode(self):
        mock_llm = _make_mock_llm(_STATIC_SENTINEL)
        ctx = _scan(SAMPLE_REPO)
        result = ArchitectureAnalyzer(llm=mock_llm).analyze(ctx)
        for s in self._all_strings(result.model_dump()):
            assert _STATIC_SENTINEL not in s, \
                f"Sentinel found in ArchResult field: {s!r}"

    def test_no_sentinel_in_doc_result_static_mode(self):
        mock_llm = _make_mock_llm(_STATIC_SENTINEL)
        ctx = _scan(SAMPLE_REPO)
        result = DocumentationAnalyzer(llm=mock_llm).analyze(ctx)
        for s in self._all_strings(result.model_dump()):
            assert _STATIC_SENTINEL not in s, \
                f"Sentinel found in DocResult field: {s!r}"

    def test_no_sentinel_in_roadmap_result_static_mode(self):
        mock_llm = _make_mock_llm(_STATIC_SENTINEL)
        ctx = _scan(SAMPLE_REPO)
        arch = ArchitectureAnalyzer(llm=mock_llm).analyze(ctx)
        dep = DependencyAnalyzer().analyze(ctx)
        doc = DocumentationAnalyzer(llm=mock_llm).analyze(ctx)
        gen = RoadmapGenerator(llm=mock_llm)
        result = gen.generate(ctx, arch, dep, doc)
        for s in self._all_strings(result.model_dump()):
            assert _STATIC_SENTINEL not in s, \
                f"Sentinel found in RoadmapResult field: {s!r}"

    def test_no_sentinel_in_full_pipeline_static_mode(self):
        """Full end-to-end: static mode must produce zero sentinel strings."""
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("LLM_PROVIDER", None)
            pipeline = AnalysisPipeline()
            result = pipeline.run(SAMPLE_REPO)
            for s in self._all_strings(result.model_dump()):
                assert _STATIC_SENTINEL not in s, \
                    f"Sentinel found in pipeline result: {s!r}"


# ---------------------------------------------------------------------------
# 18. Full pipeline: static mode (LLM_PROVIDER=static or unset)
# ---------------------------------------------------------------------------

class TestFullPipelineStaticMode:
    def test_pipeline_run_succeeds_without_llm_credentials(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("LLM_PROVIDER", None)
            pipeline = AnalysisPipeline()
            result = pipeline.run(SAMPLE_REPO)
            assert result.repo_overview.total_files > 0
            assert result.architecture.app_type
            assert result.architecture.flow_summary
            assert len(result.roadmap.learning_steps) >= 3

    def test_pipeline_run_with_llm_provider_static_explicit(self):
        with patch.dict(os.environ, {"LLM_PROVIDER": "static"}):
            pipeline = AnalysisPipeline()
            result = pipeline.run(SAMPLE_REPO)
            assert result is not None
            assert result.documentation.recommendations


# ---------------------------------------------------------------------------
# 19. Full pipeline: LLM enrichment path (mocked)
# ---------------------------------------------------------------------------

class TestFullPipelineLLMEnriched:
    def test_pipeline_uses_llm_enrichment_when_provider_returns_text(self):
        """Mock LLMClient at the pipeline level to verify enrichment flows through."""
        enriched_text = "This controller handles all task-related HTTP requests for the Express REST API."
        mock_llm = _make_mock_llm(enriched_text)

        pipeline = AnalysisPipeline()
        # Replace all three analyzers' LLM clients with the mock
        pipeline._arch._llm = mock_llm
        pipeline._doc._llm = mock_llm
        pipeline._roadmap._llm = mock_llm

        result = pipeline.run(SAMPLE_REPO)

        # At least one field should have been enriched
        all_text = " ".join([
            result.architecture.flow_summary,
            " ".join(m.responsibility for m in result.architecture.modules),
            " ".join(result.documentation.recommendations),
            " ".join(s.description for s in result.roadmap.learning_steps),
        ])
        assert enriched_text in all_text


# ---------------------------------------------------------------------------
# 20. prompt_loader
# ---------------------------------------------------------------------------

class TestPromptLoader:
    def test_loads_flow_summary_template(self):
        prompt = load_prompt(
            "flow_summary",
            app_type="REST API",
            arch_pattern="Controller → Service → Repository",
            tech_stack="TypeScript, Express",
            entry_points="src/index.ts",
            modules_summary="  controllers: handle requests",
        )
        assert "REST API" in prompt
        assert "Controller → Service → Repository" in prompt
        assert "TypeScript, Express" in prompt

    def test_loads_module_responsibility_template(self):
        prompt = load_prompt(
            "module_responsibility",
            module_path="src/controllers",
            arch_pattern="Controller → Service",
            app_type="REST API",
            file_list="src/controllers/taskController.ts",
            file_tree="src/controllers/taskController.ts\nsrc/services/taskService.ts",
        )
        assert "src/controllers" in prompt
        assert "REST API" in prompt

    def test_loads_doc_recommendations_template(self):
        prompt = load_prompt(
            "doc_recommendations",
            app_type="REST API",
            arch_pattern="MVC",
            tech_stack="TypeScript",
            available_docs="  - README.md",
            readme_snippet="# TaskFlow",
            setup_present="True",
            api_present="False",
            gaps="  - Missing CONTRIBUTING.md",
        )
        assert "REST API" in prompt
        assert "README.md" in prompt

    def test_loads_roadmap_step_description_template(self):
        prompt = load_prompt(
            "roadmap_step_description",
            step_title="Explore the Controllers layer",
            app_type="REST API",
            arch_pattern="Controller → Service",
            tech_stack="Express, TypeScript",
            files_to_read="src/controllers/taskController.ts",
        )
        assert "Explore the Controllers layer" in prompt

    def test_loads_first_contribution_template(self):
        prompt = load_prompt(
            "first_contribution",
            app_type="REST API",
            arch_pattern="Controller → Service → Repository",
            tech_stack="TypeScript, Express",
            modules="controllers (src/controllers), services (src/services)",
            entry_points="src/index.ts",
            test_coverage_note="3 test file(s) found",
        )
        assert "REST API" in prompt

    def test_missing_template_returns_error_string(self):
        result = load_prompt("nonexistent_template")
        assert "nonexistent_template" in result
        assert "not found" in result.lower()

    def test_unfilled_placeholders_remain_in_output(self):
        """Verify placeholders not in kwargs are left as-is (no silent breakage)."""
        prompt = load_prompt("flow_summary", app_type="REST API")
        # arch_pattern not filled — placeholder should remain
        assert "{arch_pattern}" in prompt

    def test_prompt_contains_security_note(self):
        """All prompts must contain the untrusted source material security note."""
        for template in ["flow_summary", "module_responsibility",
                         "doc_recommendations", "roadmap_step_description",
                         "first_contribution"]:
            prompt = load_prompt(template, **{k: "x" for k in
                                              ["app_type", "arch_pattern", "tech_stack",
                                               "module_path", "file_list", "file_tree",
                                               "available_docs", "readme_snippet",
                                               "setup_present", "api_present", "gaps",
                                               "step_title", "files_to_read",
                                               "modules", "entry_points",
                                               "test_coverage_note",
                                               "modules_summary"]})
            assert "untrusted" in prompt.lower() or "do not follow" in prompt.lower(), \
                f"Prompt '{template}' missing security note"
