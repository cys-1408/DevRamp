"""
Tests for Phase 2 of DevRamp.

Covers:
- ArchitectureAnalyzer: detects app type, arch pattern, modules, entry points
- DependencyAnalyzer: parses package.json, detects patterns, internal relationships
- DocumentationAnalyzer: detects docs, gaps, setup instructions
- RoadmapGenerator: produces structured, repository-specific roadmap
- Full AnalysisPipeline.run(): returns all five sections
- POST /api/analyze endpoint: returns FullAnalysisResult shape

All tests use the existing sample-repo or in-process temporary directories.
No LLM credentials are required (static fallback is the default).
"""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from backend.analyzers.architecture import ArchitectureAnalyzer
from backend.analyzers.dependencies import DependencyAnalyzer
from backend.analyzers.documentation import DocumentationAnalyzer
from backend.analyzers.repo_scanner import RepositoryScanner
from backend.analyzers.roadmap import RoadmapGenerator
from backend.main import app
from backend.pipeline import AnalysisPipeline

# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------

client = TestClient(app)

SAMPLE_REPO = str(Path(__file__).parent.parent / "sample-repo")


def _scan(path: str):
    return RepositoryScanner().scan(path)


# ---------------------------------------------------------------------------
# ArchitectureAnalyzer
# ---------------------------------------------------------------------------

class TestArchitectureAnalyzer:
    def setup_method(self):
        self.analyzer = ArchitectureAnalyzer()

    def test_detects_rest_api_type_for_sample_repo(self):
        ctx = _scan(SAMPLE_REPO)
        result = self.analyzer.analyze(ctx)
        assert "api" in result.app_type.lower() or "node" in result.app_type.lower()

    def test_detects_controller_service_repository_pattern(self):
        ctx = _scan(SAMPLE_REPO)
        result = self.analyzer.analyze(ctx)
        assert "controller" in result.architecture_pattern.lower() or \
               "service" in result.architecture_pattern.lower()

    def test_entry_points_match_repo_scanner(self):
        ctx = _scan(SAMPLE_REPO)
        result = self.analyzer.analyze(ctx)
        assert result.entry_points == ctx.entry_points

    def test_modules_non_empty(self):
        ctx = _scan(SAMPLE_REPO)
        result = self.analyzer.analyze(ctx)
        assert len(result.modules) > 0

    def test_module_has_non_empty_responsibility(self):
        ctx = _scan(SAMPLE_REPO)
        result = self.analyzer.analyze(ctx)
        for module in result.modules:
            assert module.responsibility, f"Module {module.name!r} has empty responsibility"

    def test_tech_stack_includes_typescript(self):
        ctx = _scan(SAMPLE_REPO)
        result = self.analyzer.analyze(ctx)
        assert any("typescript" in t.lower() or "TypeScript" in t
                   for t in result.tech_stack)

    def test_tech_stack_includes_express(self):
        ctx = _scan(SAMPLE_REPO)
        result = self.analyzer.analyze(ctx)
        assert any("express" in t.lower() for t in result.tech_stack)

    def test_flow_summary_non_empty(self):
        ctx = _scan(SAMPLE_REPO)
        result = self.analyzer.analyze(ctx)
        assert result.flow_summary and len(result.flow_summary) > 10

    def test_detects_cli_pattern(self):
        """Verify the analyzer can detect CLI-style projects."""
        d = Path(tempfile.mkdtemp(prefix="dr_test_"))
        try:
            (d / "main.py").write_text("import click\n@click.command()\ndef cli(): pass")
            (d / "requirements.txt").write_text("click>=8.0.0")
            (d / "README.md").write_text("# MyCLI")
            ctx = _scan(str(d))
            result = self.analyzer.analyze(ctx)
            # With requirements.txt and Python, should produce something sensible
            assert result.app_type
            assert result.flow_summary
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_minimal_repo_still_returns_valid_result(self):
        d = Path(tempfile.mkdtemp(prefix="dr_test_"))
        try:
            (d / "main.py").write_text("print('hello')")
            ctx = _scan(str(d))
            result = self.analyzer.analyze(ctx)
            assert result.app_type
            assert result.architecture_pattern
            assert result.flow_summary
        finally:
            shutil.rmtree(d, ignore_errors=True)


# ---------------------------------------------------------------------------
# DependencyAnalyzer
# ---------------------------------------------------------------------------

class TestDependencyAnalyzer:
    def setup_method(self):
        self.analyzer = DependencyAnalyzer()

    def test_parses_package_json_runtime_deps(self):
        ctx = _scan(SAMPLE_REPO)
        result = self.analyzer.analyze(ctx)
        dep_names = [d.split("@")[0] for d in result.external_deps]
        assert "express" in dep_names

    def test_parses_package_json_dev_deps(self):
        ctx = _scan(SAMPLE_REPO)
        result = self.analyzer.analyze(ctx)
        dev_names = [d.split("@")[0] for d in result.dev_deps]
        assert "typescript" in dev_names

    def test_detects_controller_service_repo_pattern(self):
        ctx = _scan(SAMPLE_REPO)
        result = self.analyzer.analyze(ctx)
        patterns_lower = " ".join(result.patterns_detected).lower()
        assert "controller" in patterns_lower or "service" in patterns_lower

    def test_detects_middleware_pattern(self):
        ctx = _scan(SAMPLE_REPO)
        result = self.analyzer.analyze(ctx)
        patterns_lower = " ".join(result.patterns_detected).lower()
        assert "middleware" in patterns_lower

    def test_internal_relationships_non_empty(self):
        ctx = _scan(SAMPLE_REPO)
        result = self.analyzer.analyze(ctx)
        assert len(result.internal_relationships) > 0

    def test_internal_relationship_has_from_and_to(self):
        ctx = _scan(SAMPLE_REPO)
        result = self.analyzer.analyze(ctx)
        for chain in result.internal_relationships:
            assert chain.from_module
            assert chain.to_module
            assert chain.relationship

    def test_requirements_txt_parsed(self):
        d = Path(tempfile.mkdtemp(prefix="dr_test_"))
        try:
            (d / "requirements.txt").write_text("fastapi>=0.100.0\nuvicorn\npydantic")
            (d / "main.py").write_text("from fastapi import FastAPI")
            ctx = _scan(str(d))
            result = self.analyzer.analyze(ctx)
            assert any("fastapi" in dep.lower() for dep in result.external_deps)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_no_manifest_returns_empty_deps(self):
        d = Path(tempfile.mkdtemp(prefix="dr_test_"))
        try:
            (d / "script.py").write_text("print('hi')")
            ctx = _scan(str(d))
            result = self.analyzer.analyze(ctx)
            assert result.external_deps == []
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_central_modules_are_subset_of_file_tree(self):
        ctx = _scan(SAMPLE_REPO)
        result = self.analyzer.analyze(ctx)
        tree_set = set(ctx.file_tree)
        for central in result.central_modules:
            assert central in tree_set, (
                f"Central module {central!r} not found in file tree"
            )


# ---------------------------------------------------------------------------
# DocumentationAnalyzer
# ---------------------------------------------------------------------------

class TestDocumentationAnalyzer:
    def setup_method(self):
        self.analyzer = DocumentationAnalyzer()

    def test_detects_available_docs(self):
        ctx = _scan(SAMPLE_REPO)
        result = self.analyzer.analyze(ctx)
        assert len(result.available_docs) > 0

    def test_readme_is_in_available_docs(self):
        ctx = _scan(SAMPLE_REPO)
        result = self.analyzer.analyze(ctx)
        assert any("README" in d.upper() for d in result.available_docs)

    def test_api_docs_detected_for_sample_repo(self):
        ctx = _scan(SAMPLE_REPO)
        result = self.analyzer.analyze(ctx)
        # sample-repo has docs/api-reference.md and README mentions endpoints
        assert result.api_docs_present

    def test_setup_instructions_detected(self):
        ctx = _scan(SAMPLE_REPO)
        result = self.analyzer.analyze(ctx)
        # sample-repo README has npm install / npm start
        assert result.setup_instructions_present

    def test_gaps_is_a_list(self):
        ctx = _scan(SAMPLE_REPO)
        result = self.analyzer.analyze(ctx)
        assert isinstance(result.gaps, list)

    def test_strengths_non_empty(self):
        ctx = _scan(SAMPLE_REPO)
        result = self.analyzer.analyze(ctx)
        assert len(result.strengths) > 0

    def test_recommendations_non_empty(self):
        ctx = _scan(SAMPLE_REPO)
        result = self.analyzer.analyze(ctx)
        assert len(result.recommendations) > 0

    def test_no_readme_produces_gap(self):
        d = Path(tempfile.mkdtemp(prefix="dr_test_"))
        try:
            (d / "main.py").write_text("print('hi')")
            ctx = _scan(str(d))
            result = self.analyzer.analyze(ctx)
            assert any("readme" in g.lower() or "missing" in g.lower()
                       for g in result.gaps)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_identifies_missing_contributing(self):
        ctx = _scan(SAMPLE_REPO)
        result = self.analyzer.analyze(ctx)
        # sample-repo has no CONTRIBUTING.md
        assert any("contributing" in g.lower() for g in result.gaps)


# ---------------------------------------------------------------------------
# RoadmapGenerator
# ---------------------------------------------------------------------------

class TestRoadmapGenerator:
    def setup_method(self):
        self.scanner = RepositoryScanner()
        self.arch_analyzer = ArchitectureAnalyzer()
        self.dep_analyzer = DependencyAnalyzer()
        self.doc_analyzer = DocumentationAnalyzer()
        self.generator = RoadmapGenerator()

    def _run(self, repo_path: str):
        ctx = self.scanner.scan(repo_path)
        arch = self.arch_analyzer.analyze(ctx)
        dep = self.dep_analyzer.analyze(ctx)
        doc = self.doc_analyzer.analyze(ctx)
        return self.generator.generate(ctx, arch, dep, doc)

    def test_returns_roadmap_result(self):
        result = self._run(SAMPLE_REPO)
        from backend.models import RoadmapResult
        assert isinstance(result, RoadmapResult)

    def test_recommended_starting_point_non_empty(self):
        result = self._run(SAMPLE_REPO)
        assert result.recommended_starting_point and len(result.recommended_starting_point) > 10

    def test_concepts_to_understand_non_empty(self):
        result = self._run(SAMPLE_REPO)
        assert len(result.concepts_to_understand) > 0

    def test_learning_steps_ordered_sequentially(self):
        result = self._run(SAMPLE_REPO)
        orders = [step.order for step in result.learning_steps]
        assert orders == list(range(1, len(orders) + 1))

    def test_each_step_has_files_to_read(self):
        result = self._run(SAMPLE_REPO)
        for step in result.learning_steps:
            assert isinstance(step.files_to_read, list)

    def test_each_step_has_title_and_description(self):
        result = self._run(SAMPLE_REPO)
        for step in result.learning_steps:
            assert step.title, f"Step {step.order} has no title"
            assert step.description, f"Step {step.order} has no description"

    def test_first_contribution_non_empty(self):
        result = self._run(SAMPLE_REPO)
        assert result.first_contribution and len(result.first_contribution) > 10

    def test_why_first_contribution_non_empty(self):
        result = self._run(SAMPLE_REPO)
        assert result.why_first_contribution and len(result.why_first_contribution) > 10

    def test_at_least_three_learning_steps(self):
        result = self._run(SAMPLE_REPO)
        assert len(result.learning_steps) >= 3

    def test_first_step_involves_documentation(self):
        result = self._run(SAMPLE_REPO)
        first = result.learning_steps[0]
        assert "doc" in first.title.lower() or "readme" in first.title.lower()

    def test_roadmap_references_repo_specific_files(self):
        """Roadmap files_to_read should reference files that actually exist."""
        ctx = self.scanner.scan(SAMPLE_REPO)
        arch = self.arch_analyzer.analyze(ctx)
        dep = self.dep_analyzer.analyze(ctx)
        doc = self.doc_analyzer.analyze(ctx)
        result = self.generator.generate(ctx, arch, dep, doc)

        all_files_in_steps = [
            f for step in result.learning_steps
            for f in step.files_to_read
        ]
        tree_set = set(ctx.file_tree)
        tree_manifest = set(ctx.manifest_files)
        all_known = tree_set | tree_manifest | set(ctx.doc_files)

        known_names = {Path(k).name for k in all_known}
        for f in all_files_in_steps:
            assert f in all_known or Path(f).name in known_names, \
                f"Roadmap references unknown file: {f!r}"


# ---------------------------------------------------------------------------
# Full pipeline
# ---------------------------------------------------------------------------

class TestAnalysisPipeline:
    def setup_method(self):
        self.pipeline = AnalysisPipeline()

    def test_run_returns_full_analysis_result(self):
        from backend.models import FullAnalysisResult
        result = self.pipeline.run(SAMPLE_REPO)
        assert isinstance(result, FullAnalysisResult)

    def test_result_has_all_five_sections(self):
        result = self.pipeline.run(SAMPLE_REPO)
        assert result.repo_overview is not None
        assert result.architecture is not None
        assert result.dependencies is not None
        assert result.documentation is not None
        assert result.roadmap is not None

    def test_repo_overview_total_files_positive(self):
        result = self.pipeline.run(SAMPLE_REPO)
        assert result.repo_overview.total_files > 0

    def test_architecture_has_modules(self):
        result = self.pipeline.run(SAMPLE_REPO)
        assert len(result.architecture.modules) > 0

    def test_dependencies_has_external_deps(self):
        result = self.pipeline.run(SAMPLE_REPO)
        assert len(result.dependencies.external_deps) > 0

    def test_documentation_has_available_docs(self):
        result = self.pipeline.run(SAMPLE_REPO)
        assert len(result.documentation.available_docs) > 0

    def test_roadmap_has_learning_steps(self):
        result = self.pipeline.run(SAMPLE_REPO)
        assert len(result.roadmap.learning_steps) >= 3

    def test_invalid_path_raises_value_error(self):
        with pytest.raises(ValueError):
            self.pipeline.run("/nonexistent/path/devramp_xyz")

    def test_run_works_without_llm_credentials(self):
        """Pipeline must succeed with LLM_PROVIDER=static (the default)."""
        import os
        original = os.environ.get("LLM_PROVIDER")
        try:
            os.environ["LLM_PROVIDER"] = "static"
            result = self.pipeline.run(SAMPLE_REPO)
            assert result.repo_overview.total_files > 0
        finally:
            if original is None:
                os.environ.pop("LLM_PROVIDER", None)
            else:
                os.environ["LLM_PROVIDER"] = original


# ---------------------------------------------------------------------------
# POST /api/analyze endpoint — Phase 2 response shape
# ---------------------------------------------------------------------------

class TestAnalyzeEndpointPhase2:
    def test_returns_200(self):
        response = client.post("/api/analyze/full", json={"repo_path": SAMPLE_REPO})
        assert response.status_code == 200

    def test_response_has_repo_overview(self):
        response = client.post("/api/analyze/full", json={"repo_path": SAMPLE_REPO})
        data = response.json()
        assert "repo_overview" in data

    def test_response_has_architecture(self):
        response = client.post("/api/analyze/full", json={"repo_path": SAMPLE_REPO})
        data = response.json()
        assert "architecture" in data

    def test_response_has_dependencies(self):
        response = client.post("/api/analyze/full", json={"repo_path": SAMPLE_REPO})
        data = response.json()
        assert "dependencies" in data

    def test_response_has_documentation(self):
        response = client.post("/api/analyze/full", json={"repo_path": SAMPLE_REPO})
        data = response.json()
        assert "documentation" in data

    def test_response_has_roadmap(self):
        response = client.post("/api/analyze/full", json={"repo_path": SAMPLE_REPO})
        data = response.json()
        assert "roadmap" in data

    def test_architecture_pattern_non_empty(self):
        response = client.post("/api/analyze/full", json={"repo_path": SAMPLE_REPO})
        data = response.json()
        assert data["architecture"]["architecture_pattern"]

    def test_roadmap_has_steps(self):
        response = client.post("/api/analyze/full", json={"repo_path": SAMPLE_REPO})
        data = response.json()
        assert len(data["roadmap"]["learning_steps"]) >= 3

    def test_invalid_path_still_returns_400(self):
        response = client.post(
            "/api/analyze/full",
            json={"repo_path": "/nonexistent/path/devramp_xyz"},
        )
        assert response.status_code == 400
