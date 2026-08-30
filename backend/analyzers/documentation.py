"""
DocumentationAnalyzer — Phase 2 analysis module.

Analyzes the repository's documentation:
- Presence and quality of README
- API documentation
- Setup instructions
- Missing documentation areas

Phase 5: LLM enrichment
-----------------------
When a real LLM provider is configured, the deterministic analysis runs
first to produce a complete, valid result.  The LLM then enriches:

  - DocResult.recommendations — actionable, repository-specific suggestions

All structured/typed fields (available_docs, setup_instructions_present,
api_docs_present, detected gaps, detected strengths) remain deterministic
and are NEVER replaced by LLM output.

If the LLM is unavailable or returns a non-useful response, the
deterministic recommendations are used unchanged.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

from backend.llm_client import LLMClient, is_llm_response
from backend.models import DocResult, RepoContext
from backend.prompt_loader import load_prompt

logger = logging.getLogger("devramp.documentation")

# ---------------------------------------------------------------------------
# Heuristics
# ---------------------------------------------------------------------------

# Keywords that indicate setup/installation instructions in a README.
_SETUP_KEYWORDS = re.compile(
    r'\b(install|setup|getting started|quick start|prerequisites|requirements'
    r'|npm install|pip install|go get|cargo build|make|docker)'
    r'\b',
    re.IGNORECASE,
)

# Keywords that indicate API documentation.
_API_DOC_KEYWORDS = re.compile(
    r'\b(endpoint|route|api|GET|POST|PUT|DELETE|PATCH|curl|request|response'
    r'|swagger|openapi|graphql)\b',
    re.IGNORECASE,
)

# Important documentation that is commonly expected but often missing.
_EXPECTED_DOC_PATTERNS = [
    ("CONTRIBUTING.md",   "CONTRIBUTING.md — contribution guidelines"),
    ("CHANGELOG",         "CHANGELOG — version history and migration notes"),
    ("CODE_OF_CONDUCT",   "CODE_OF_CONDUCT — community guidelines"),
    ("LICENSE",           "LICENSE — open-source license"),
    ("ARCHITECTURE",      "Architecture documentation (ARCHITECTURE.md or docs/architecture.*)"),
    (".env.example",      "Environment variable reference (.env.example)"),
    ("docker",            "Docker / deployment guide"),
]


class DocumentationAnalyzer:
    """Analyzes the documentation coverage of a repository."""

    def __init__(self, llm: LLMClient | None = None) -> None:
        self._llm = llm or LLMClient()

    def analyze(self, ctx: RepoContext) -> DocResult:
        """
        Analyze documentation coverage of *ctx*.

        Step 1 — Deterministic analysis (always produces a complete result).
        Step 2 — Optional LLM enrichment of recommendations.
        """
        # ------------------------------------------------------------------
        # Step 1: Deterministic analysis
        # ------------------------------------------------------------------
        available_docs = list(ctx.doc_files)
        tree_str = " ".join(ctx.file_tree + ctx.doc_files).lower()
        readme = ctx.readme_content.lower()

        setup_present = bool(_SETUP_KEYWORDS.search(readme))
        api_present = self._detect_api_docs(ctx)
        strengths = self._identify_strengths(ctx, setup_present, api_present)
        gaps = self._identify_gaps(ctx, tree_str, setup_present, api_present)
        recommendations = self._generate_recommendations(gaps, ctx)

        # ------------------------------------------------------------------
        # Step 2: Optional LLM enrichment of recommendations
        # ------------------------------------------------------------------
        recommendations = self._enrich_recommendations(
            ctx=ctx,
            recommendations=recommendations,
            gaps=gaps,
            setup_present=setup_present,
            api_present=api_present,
            available_docs=available_docs,
        )

        return DocResult(
            available_docs=available_docs,
            strengths=strengths,
            gaps=gaps,
            setup_instructions_present=setup_present,
            api_docs_present=api_present,
            recommendations=recommendations,
        )

    # ------------------------------------------------------------------
    # LLM enrichment
    # ------------------------------------------------------------------

    def _enrich_recommendations(
        self,
        ctx: RepoContext,
        recommendations: list[str],
        gaps: list[str],
        setup_present: bool,
        api_present: bool,
        available_docs: list[str],
    ) -> list[str]:
        """
        Use the LLM to generate repository-specific recommendations.

        Falls back to *recommendations* (deterministic) if the LLM is
        unavailable or the response cannot be parsed into a usable list.
        """
        # Gather arch context from the scan data we have available.
        # We don't have ArchResult here, so derive minimal context.
        tree_lower = " ".join(ctx.file_tree).lower()
        if "controllers" in tree_lower or "routes" in tree_lower:
            app_type = "REST API"
            arch_pattern = "Controller → Service → Repository"
        elif "react" in tree_lower or "vue" in tree_lower:
            app_type = "Frontend SPA"
            arch_pattern = "Component-based"
        else:
            app_type = "Software Project"
            arch_pattern = "Modular"

        tech_stack = ", ".join(list(ctx.languages.keys())[:3]) or "unknown"

        prompt = load_prompt(
            "doc_recommendations",
            app_type=app_type,
            arch_pattern=arch_pattern,
            tech_stack=tech_stack,
            available_docs="\n".join(f"  - {d}" for d in available_docs) or "  (none found)",
            readme_snippet=ctx.readme_content[:500] or "(no README)",
            setup_present=str(setup_present),
            api_present=str(api_present),
            gaps="\n".join(f"  - {g}" for g in gaps) or "  (none detected)",
        )

        try:
            llm_text = self._llm.complete(prompt)
        except Exception as exc:
            logger.warning("LLM call failed for doc recommendations: %s", exc)
            return recommendations

        if not is_llm_response(llm_text):
            return recommendations

        # Parse numbered list from LLM response.
        parsed = _parse_numbered_list(llm_text)
        if parsed:
            logger.debug("LLM enriched doc recommendations (%d items)", len(parsed))
            return parsed

        # If parsing failed but we got a non-empty response, use it as a
        # single recommendation alongside deterministic ones.
        cleaned = llm_text.strip()
        if len(cleaned) > 20:
            return recommendations + [cleaned]

        return recommendations

    # ------------------------------------------------------------------
    # Deterministic helpers (unchanged from Phase 2)
    # ------------------------------------------------------------------

    @staticmethod
    def _detect_api_docs(ctx: RepoContext) -> bool:
        """Check README and doc files for API documentation content."""
        if _API_DOC_KEYWORDS.search(ctx.readme_content):
            return True
        api_file_names = {"api-reference.md", "api.md", "openapi.yaml",
                          "openapi.json", "swagger.yaml", "swagger.json"}
        for doc in ctx.doc_files:
            if Path(doc).name.lower() in api_file_names:
                return True
        return False

    @staticmethod
    def _identify_strengths(
        ctx: RepoContext,
        setup_present: bool,
        api_present: bool,
    ) -> list[str]:
        strengths: list[str] = []

        if ctx.readme_content and len(ctx.readme_content) >= 200:
            strengths.append("README exists and provides a meaningful project overview.")

        if setup_present:
            strengths.append("README includes setup or installation instructions.")

        if api_present:
            strengths.append("API documentation or endpoint reference is available.")

        if any("CONTRIBUTING" in d for d in ctx.doc_files):
            strengths.append("CONTRIBUTING guide helps new contributors get started.")

        if any("LICENSE" in d.upper() for d in ctx.doc_files):
            strengths.append("License file is present.")

        if len(ctx.doc_files) > 2:
            strengths.append(
                f"{len(ctx.doc_files)} documentation files found — good documentation coverage."
            )

        if not strengths:
            strengths.append(
                "Some documentation files are present; further investment would improve onboarding."
            )

        return strengths

    def _identify_gaps(
        self,
        ctx: RepoContext,
        tree_str: str,
        setup_present: bool,
        api_present: bool,
    ) -> list[str]:
        gaps: list[str] = []

        if not ctx.readme_content or len(ctx.readme_content) < 50:
            gaps.append("README is missing or very short.")

        if not setup_present and ctx.readme_content:
            gaps.append("README does not include setup or installation instructions.")

        if not api_present and self._project_has_api(ctx):
            gaps.append(
                "No API documentation found despite the project appearing to be an API server."
            )

        for pattern, description in _EXPECTED_DOC_PATTERNS:
            if pattern.lower() not in tree_str:
                if pattern in ("CONTRIBUTING.md", "CHANGELOG", "LICENSE"):
                    gaps.append(f"Missing: {description}")

        return gaps

    @staticmethod
    def _project_has_api(ctx: RepoContext) -> bool:
        tree_lower = " ".join(ctx.file_tree).lower()
        return any(
            sig in tree_lower
            for sig in ("controllers/", "controller/", "routes/", "handlers/")
        )

    @staticmethod
    def _generate_recommendations(gaps: list[str], ctx: RepoContext) -> list[str]:
        recs: list[str] = []

        if any("setup" in g.lower() for g in gaps):
            recs.append(
                "Add a 'Getting Started' section to README with step-by-step "
                "installation and run instructions."
            )

        if any("api" in g.lower() for g in gaps):
            recs.append(
                "Add an API reference section to README or create a docs/api.md "
                "listing all endpoints with example request/response pairs."
            )

        if any("contributing" in g.lower() for g in gaps):
            recs.append(
                "Create CONTRIBUTING.md describing how to fork, branch, test, and "
                "submit a pull request."
            )

        if any("changelog" in g.lower() for g in gaps):
            recs.append(
                "Start a CHANGELOG.md to document breaking changes and notable updates."
            )

        if any("license" in g.lower() for g in gaps):
            recs.append("Add a LICENSE file to clarify usage rights.")

        if not recs:
            recs.append(
                "Documentation is in good shape. Consider adding inline code examples "
                "or a tutorial for common use-cases."
            )

        return recs


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _parse_numbered_list(text: str) -> list[str]:
    """
    Extract items from a numbered list in LLM output.

    Handles formats like:
      1. Item text
      1) Item text
    """
    lines = text.strip().splitlines()
    items: list[str] = []
    current: list[str] = []

    for line in lines:
        stripped = line.strip()
        if re.match(r'^\d+[.)]\s+', stripped):
            if current:
                items.append(" ".join(current))
            current = [re.sub(r'^\d+[.)]\s+', '', stripped)]
        elif stripped and current:
            current.append(stripped)

    if current:
        items.append(" ".join(current))

    # Filter out very short or empty items.
    return [item for item in items if len(item) > 10]
