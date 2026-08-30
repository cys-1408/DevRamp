"""
Pydantic models for DevRamp.

Phase 1: AnalyzeRequest, RepoContext, RepoOverviewResult.
Phase 2: ArchResult, DepResult, DocResult, RoadmapResult, FullAnalysisResult.
Phase 3: AnalysisEvent (SSE envelope).
"""

from __future__ import annotations

from pydantic import BaseModel, field_validator


# ---------------------------------------------------------------------------
# Request
# ---------------------------------------------------------------------------

class AnalyzeRequest(BaseModel):
    repo_path: str

    @field_validator("repo_path")
    @classmethod
    def strip_whitespace(cls, v: str) -> str:
        return v.strip()


# ---------------------------------------------------------------------------
# Intermediate context produced by RepositoryScanner (no LLM)
# ---------------------------------------------------------------------------

class RepoContext(BaseModel):
    """Complete picture of a repository gathered by static file-system analysis."""

    root_path: str
    """Absolute, normalised path to the repository root."""

    file_tree: list[str]
    """Relative paths of all scanned files (gitignore-filtered, capped at 200)."""

    total_files: int
    """Total number of files found before the tree cap is applied."""

    languages: dict[str, int]
    """Mapping of language name to file count, e.g. {"Python": 12, "TypeScript": 4}."""

    extensions: dict[str, int]
    """Raw extension counts, e.g. {".py": 12, ".ts": 4}."""

    top_level_dirs: list[str]
    """Names of directories directly under the repo root."""

    manifest_files: list[str]
    """Relative paths to known project manifest / config files found in the repo."""

    entry_points: list[str]
    """Relative paths to likely application entry-point files."""

    readme_content: str
    """Content of the primary README file, truncated to 4 000 characters."""

    doc_files: list[str]
    """Relative paths to documentation files (README*, docs/, *.md, etc.)."""


# ---------------------------------------------------------------------------
# Phase 1: repo overview (returned directly by scanner)
# ---------------------------------------------------------------------------

class RepoOverviewResult(BaseModel):
    """Structured overview derived purely from RepositoryScanner output."""

    root_path: str
    total_files: int
    languages: dict[str, int]
    extensions: dict[str, int]
    top_level_dirs: list[str]
    manifest_files: list[str]
    entry_points: list[str]
    doc_files: list[str]
    file_tree: list[str]
    readme_snippet: str
    """First 500 characters of the README, for a quick preview."""


# ---------------------------------------------------------------------------
# Phase 2: ArchResult
# ---------------------------------------------------------------------------

class ModuleInfo(BaseModel):
    """Describes a single logical module or layer in the codebase."""

    name: str
    """Human-readable name, e.g. 'TaskController'."""

    path: str
    """Relative file path, e.g. 'src/controllers/taskController.ts'."""

    responsibility: str
    """One-sentence description of what this module does."""


class ArchResult(BaseModel):
    """Output of ArchitectureAnalyzer."""

    app_type: str
    """High-level application type, e.g. 'REST API', 'CLI tool', 'web frontend'."""

    architecture_pattern: str
    """Detected pattern, e.g. 'MVC', 'Controller-Service-Repository', 'Monolith'."""

    entry_points: list[str]
    """Relative paths to the detected application entry points."""

    modules: list[ModuleInfo]
    """Key modules/layers identified in the codebase."""

    flow_summary: str
    """Human-readable description of the high-level request or application flow."""

    tech_stack: list[str]
    """Primary technologies/frameworks detected (e.g. ['Express', 'TypeScript'])."""


# ---------------------------------------------------------------------------
# Phase 2: DepResult
# ---------------------------------------------------------------------------

class DependencyChain(BaseModel):
    """A meaningful dependency relationship between two modules."""

    from_module: str
    to_module: str
    relationship: str
    """Brief description, e.g. 'imports and instantiates'."""


class DepResult(BaseModel):
    """Output of DependencyAnalyzer."""

    external_deps: list[str]
    """Runtime dependencies declared in the manifest, e.g. ['express@^4.18.2']."""

    dev_deps: list[str]
    """Development-only dependencies."""

    internal_relationships: list[DependencyChain]
    """Key internal module-to-module dependencies inferred from file structure."""

    patterns_detected: list[str]
    """High-level patterns identified, e.g. ['Controller→Service→Repository']."""

    central_modules: list[str]
    """Relative paths to files that appear to be widely imported or pivotal."""


# ---------------------------------------------------------------------------
# Phase 2: DocResult
# ---------------------------------------------------------------------------

class DocResult(BaseModel):
    """Output of DocumentationAnalyzer."""

    available_docs: list[str]
    """Documentation files found in the repo (relative paths)."""

    strengths: list[str]
    """What the existing documentation does well."""

    gaps: list[str]
    """Missing or incomplete documentation areas."""

    setup_instructions_present: bool
    """Whether setup/installation instructions were detected."""

    api_docs_present: bool
    """Whether API documentation (routes, endpoints) was detected."""

    recommendations: list[str]
    """Concrete, actionable suggestions for improving documentation."""


# ---------------------------------------------------------------------------
# Phase 2: RoadmapResult
# ---------------------------------------------------------------------------

class RoadmapStep(BaseModel):
    """A single step in the onboarding learning path."""

    order: int
    title: str
    description: str
    files_to_read: list[str]
    """Specific files the new developer should read for this step."""


class RoadmapResult(BaseModel):
    """Output of RoadmapGenerator."""

    recommended_starting_point: str
    """The single most important file or concept to start with."""

    concepts_to_understand: list[str]
    """Key concepts a new developer needs to grasp before contributing."""

    learning_steps: list[RoadmapStep]
    """Ordered step-by-step onboarding path."""

    first_contribution: str
    """Specific, actionable suggestion for a safe first contribution."""

    why_first_contribution: str
    """Explanation of why that area is suitable for a beginner."""


# ---------------------------------------------------------------------------
# Phase 2: Full pipeline result (all five sections)
# ---------------------------------------------------------------------------

class FullAnalysisResult(BaseModel):
    """Combined output of the full DevRamp analysis pipeline."""

    repo_overview: RepoOverviewResult
    architecture: ArchResult
    dependencies: DepResult
    documentation: DocResult
    roadmap: RoadmapResult


# ---------------------------------------------------------------------------
# Phase 3: SSE envelope (used from Phase 3 onwards)
# ---------------------------------------------------------------------------

class AnalysisEvent(BaseModel):
    type: str
    status: str
    data: dict
