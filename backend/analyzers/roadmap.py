"""
RoadmapGenerator — Phase 2 analysis module.

Synthesizes the outputs of all three upstream analyzers plus the RepoContext
to generate a personalized, repository-specific developer onboarding roadmap.

Phase 5: LLM enrichment
-----------------------
When a real LLM provider is configured, the deterministic roadmap is built
first (always producing a complete, valid result).  The LLM then enriches:

  - RoadmapStep.description       — per-step explanation of why it matters
  - RoadmapResult.first_contribution     — specific safe first contribution
  - RoadmapResult.why_first_contribution — explanation of why it's appropriate

All structured/typed fields (learning_steps ordering, files_to_read,
recommended_starting_point, concepts_to_understand) remain deterministic
and are NEVER replaced by LLM output.

If the LLM is unavailable or returns a non-useful response, the
deterministic roadmap is used unchanged.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

from backend.llm_client import LLMClient, is_llm_response
from backend.models import (
    ArchResult,
    DepResult,
    DocResult,
    RepoContext,
    RoadmapResult,
    RoadmapStep,
)
from backend.prompt_loader import load_prompt

logger = logging.getLogger("devramp.roadmap")


# ---------------------------------------------------------------------------
# Module-level helpers
# ---------------------------------------------------------------------------

def _build_tree_prefix_map(file_tree: list[str]) -> dict[str, list[str]]:
    """
    Build a mapping from directory prefix to list of files inside it.

    e.g. {"src/models": ["src/models/task.ts", "src/models/user.ts"], ...}
    """
    prefix_map: dict[str, list[str]] = {}
    for f in file_tree:
        parts = Path(f).parts
        for i in range(1, len(parts)):
            prefix = "/".join(parts[:i])
            prefix_map.setdefault(prefix, []).append(f)
    return prefix_map


class RoadmapGenerator:
    """Generates a personalized onboarding roadmap from analysis results."""

    def __init__(self, llm: LLMClient | None = None) -> None:
        self._llm = llm or LLMClient()
        self._tree_by_prefix: dict[str, list[str]] = {}

    def generate(
        self,
        ctx: RepoContext,
        arch: ArchResult,
        dep: DepResult,
        doc: DocResult,
    ) -> RoadmapResult:
        """
        Build an onboarding roadmap from the combined analysis.

        Step 1 — Deterministic roadmap (always complete, always valid).
        Step 2 — Optional LLM enrichment of natural-language fields.

        Parameters
        ----------
        ctx:  RepoContext from RepositoryScanner.
        arch: ArchResult from ArchitectureAnalyzer.
        dep:  DepResult from DependencyAnalyzer.
        doc:  DocResult from DocumentationAnalyzer.
        """
        # Build a lookup: directory prefix → actual files in that directory
        self._tree_by_prefix = _build_tree_prefix_map(ctx.file_tree)

        # ------------------------------------------------------------------
        # Step 1: Deterministic roadmap
        # ------------------------------------------------------------------
        concepts = self._identify_concepts(ctx, arch, dep)
        steps = self._build_learning_steps(ctx, arch, dep, doc)
        starting_point = self._pick_starting_point(ctx, arch, doc)
        first_contribution, why = self._suggest_first_contribution(ctx, arch, dep)

        # ------------------------------------------------------------------
        # Step 2: Optional LLM enrichment
        # ------------------------------------------------------------------
        steps = self._enrich_step_descriptions(ctx, arch, steps)
        first_contribution, why = self._enrich_first_contribution(
            ctx, arch, dep, first_contribution, why
        )

        return RoadmapResult(
            recommended_starting_point=starting_point,
            concepts_to_understand=concepts,
            learning_steps=steps,
            first_contribution=first_contribution,
            why_first_contribution=why,
        )

    # ------------------------------------------------------------------
    # LLM enrichment helpers
    # ------------------------------------------------------------------

    def _enrich_step_descriptions(
        self,
        ctx: RepoContext,
        arch: ArchResult,
        steps: list[RoadmapStep],
    ) -> list[RoadmapStep]:
        """
        Use the LLM to improve per-step descriptions.

        Only enriches steps that have files_to_read (steps without specific
        files already have generic descriptions that the LLM cannot improve).
        """
        enriched: list[RoadmapStep] = []

        for step in steps:
            if not step.files_to_read:
                enriched.append(step)
                continue

            prompt = load_prompt(
                "roadmap_step_description",
                step_title=step.title,
                app_type=arch.app_type,
                arch_pattern=arch.architecture_pattern,
                tech_stack=", ".join(arch.tech_stack[:4]) or "unknown",
                files_to_read=", ".join(step.files_to_read),
            )

            try:
                llm_text = self._llm.complete(prompt)
            except Exception as exc:
                logger.warning("LLM call failed for step %d: %s", step.order, exc)
                llm_text = ""

            if is_llm_response(llm_text):
                cleaned = llm_text.strip()
                # Accept 2–3 sentences; guard against very long responses.
                if 20 <= len(cleaned) <= 400:
                    logger.debug("LLM enriched step %d description", step.order)
                    enriched.append(RoadmapStep(
                        order=step.order,
                        title=step.title,
                        description=cleaned,
                        files_to_read=step.files_to_read,
                    ))
                    continue

            enriched.append(step)

        return enriched

    def _enrich_first_contribution(
        self,
        ctx: RepoContext,
        arch: ArchResult,
        dep: DepResult,
        deterministic_contribution: str,
        deterministic_why: str,
    ) -> tuple[str, str]:
        """
        Use the LLM to suggest a more specific first contribution.

        Falls back to the deterministic suggestion if the LLM is unavailable.
        """
        test_files = [f for f in ctx.file_tree
                      if "test" in f.lower() or "spec" in f.lower()]
        test_coverage_note = (
            f"{len(test_files)} test file(s) found"
            if test_files
            else "No test files found yet"
        )

        modules_str = ", ".join(
            f"{m.name} ({m.path})" for m in arch.modules[:6]
        ) or "none detected"

        prompt = load_prompt(
            "first_contribution",
            app_type=arch.app_type,
            arch_pattern=arch.architecture_pattern,
            tech_stack=", ".join(arch.tech_stack[:4]) or "unknown",
            modules=modules_str,
            entry_points=", ".join(arch.entry_points[:3]) or "unknown",
            test_coverage_note=test_coverage_note,
        )

        try:
            llm_text = self._llm.complete(prompt)
        except Exception as exc:
            logger.warning("LLM call failed for first_contribution: %s", exc)
            return deterministic_contribution, deterministic_why

        if not is_llm_response(llm_text):
            return deterministic_contribution, deterministic_why

        paragraphs = [p.strip() for p in llm_text.strip().split("\n\n") if p.strip()]

        if len(paragraphs) >= 2:
            contribution = paragraphs[0]
            why = paragraphs[1]
            # Sanity-check lengths.
            if len(contribution) >= 15 and len(why) >= 15:
                logger.debug("LLM enriched first_contribution")
                return contribution, why

        # Single-paragraph response — use as contribution only.
        cleaned = llm_text.strip()
        if len(cleaned) >= 15:
            return cleaned, deterministic_why

        return deterministic_contribution, deterministic_why

    # ------------------------------------------------------------------
    # Step builders (all deterministic — unchanged from Phase 2)
    # ------------------------------------------------------------------

    def _build_learning_steps(
        self,
        ctx: RepoContext,
        arch: ArchResult,
        dep: DepResult,
        doc: DocResult,
    ) -> list[RoadmapStep]:
        steps: list[RoadmapStep] = []
        order = 1

        # Step 1: Read documentation
        doc_files_to_read = [f for f in doc.available_docs if "README" in f.upper()]
        doc_files_to_read += [f for f in doc.available_docs if "README" not in f.upper()]
        steps.append(RoadmapStep(
            order=order,
            title="Read the project documentation",
            description=(
                "Start by reading the README and any available documentation to "
                "understand the project's purpose, setup steps, and overall design."
            ),
            files_to_read=doc_files_to_read[:4] or ["README.md"],
        ))
        order += 1

        # Step 2: Understand the dependency landscape
        if dep.external_deps:
            top_deps = dep.external_deps[:5]
            steps.append(RoadmapStep(
                order=order,
                title="Understand the key dependencies",
                description=(
                    f"The project depends on {len(dep.external_deps)} runtime "
                    f"package(s). Familiarise yourself with the core ones: "
                    f"{', '.join(top_deps)}."
                ),
                files_to_read=[m for m in ctx.manifest_files
                               if Path(m).name in ("package.json", "requirements.txt",
                                                    "pyproject.toml", "go.mod", "Cargo.toml")][:2],
            ))
            order += 1

        # Step 3: Explore the entry point
        if arch.entry_points:
            steps.append(RoadmapStep(
                order=order,
                title="Trace the application entry point",
                description=(
                    "Read the entry point file(s) to understand how the application "
                    "starts, how it is configured, and which components are registered."
                ),
                files_to_read=arch.entry_points[:3],
            ))
            order += 1

        # Step 4: Architecture layers — one step per layer
        layer_steps = self._layer_exploration_steps(arch, order)
        steps.extend(layer_steps)
        order += len(layer_steps)

        # Step 5: Run and explore
        steps.append(RoadmapStep(
            order=order,
            title="Run the application locally",
            description=(
                "Follow the setup instructions to run the project locally. "
                "Trigger a few requests or actions and trace the execution path "
                "through the code you have already read."
            ),
            files_to_read=[m for m in ctx.manifest_files
                           if Path(m).name in ("Makefile", "package.json")][:1],
        ))
        order += 1

        # Step 6: Explore tests
        test_files = [f for f in ctx.file_tree
                      if "test" in f.lower() or "spec" in f.lower()]
        if test_files:
            steps.append(RoadmapStep(
                order=order,
                title="Read and run the test suite",
                description=(
                    "Tests are the best documentation of expected behaviour. "
                    "Read the existing tests to understand the contracts each "
                    "module is expected to satisfy, then run them to confirm "
                    "your environment is set up correctly."
                ),
                files_to_read=test_files[:4],
            ))
            order += 1

        return steps

    def _layer_exploration_steps(self, arch: ArchResult, start_order: int) -> list[RoadmapStep]:
        """Generate one exploration step per detected architectural layer."""
        steps: list[RoadmapStep] = []
        order = start_order

        layer_groups: dict[str, list[str]] = {}
        for m in arch.modules:
            name_lower = m.name.lower()
            if any(k in name_lower for k in ("controller", "handler", "route")):
                layer_groups.setdefault("Controllers / Route handlers", []).append(m.path)
            elif any(k in name_lower for k in ("service", "usecase")):
                layer_groups.setdefault("Service / Business logic", []).append(m.path)
            elif any(k in name_lower for k in ("repositor", "repo", "dal")):
                layer_groups.setdefault("Repository / Data access", []).append(m.path)
            elif any(k in name_lower for k in ("model", "schema", "entity", "type")):
                layer_groups.setdefault("Models / Domain types", []).append(m.path)
            elif any(k in name_lower for k in ("middleware", "interceptor")):
                layer_groups.setdefault("Middleware / Cross-cutting concerns", []).append(m.path)

        layer_descriptions: dict[str, str] = {
            "Controllers / Route handlers": (
                "Controllers define the HTTP routes and delegate work to services. "
                "Reading them reveals what operations the API exposes."
            ),
            "Service / Business logic": (
                "Services contain the core business rules. "
                "Understanding them is essential before making any functional change."
            ),
            "Repository / Data access": (
                "Repositories abstract the persistence layer. "
                "Understanding them shows how data is stored and retrieved."
            ),
            "Models / Domain types": (
                "Model files define the data structures used throughout the application. "
                "Reading them first provides a vocabulary for the rest of the code."
            ),
            "Middleware / Cross-cutting concerns": (
                "Middleware handles concerns like logging, authentication, and error handling "
                "that apply across all routes."
            ),
        }

        # Put Models first if present (good starting vocabulary)
        ordered_layers = []
        for priority in ("Models / Domain types", "Middleware / Cross-cutting concerns",
                         "Controllers / Route handlers", "Service / Business logic",
                         "Repository / Data access"):
            if priority in layer_groups:
                ordered_layers.append(priority)
        for key in layer_groups:
            if key not in ordered_layers:
                ordered_layers.append(key)

        for layer_name in ordered_layers:
            raw_paths = layer_groups[layer_name]
            file_paths: list[str] = []
            for p in raw_paths:
                if "." in Path(p).name:
                    file_paths.append(p)
                else:
                    children = self._tree_by_prefix.get(p, [])
                    file_paths.extend(children[:3])
            steps.append(RoadmapStep(
                order=order,
                title=f"Explore the {layer_name} layer",
                description=layer_descriptions.get(layer_name, f"Explore the {layer_name} layer."),
                files_to_read=file_paths[:3],
            ))
            order += 1

        return steps

    # ------------------------------------------------------------------
    # Concept extraction (deterministic)
    # ------------------------------------------------------------------

    def _identify_concepts(
        self,
        ctx: RepoContext,
        arch: ArchResult,
        dep: DepResult,
    ) -> list[str]:
        concepts: list[str] = []

        if arch.architecture_pattern:
            concepts.append(f"Architecture pattern: {arch.architecture_pattern}")

        for tech in arch.tech_stack[:4]:
            concepts.append(f"Framework / technology: {tech}")

        if dep.patterns_detected:
            for p in dep.patterns_detected:
                concepts.append(f"Dependency pattern: {p}")

        if "async" in ctx.readme_content.lower() or any(
            f.endswith((".ts", ".js")) for f in ctx.entry_points
        ):
            concepts.append("Asynchronous programming (async/await)")

        return concepts

    # ------------------------------------------------------------------
    # Starting point and first contribution (deterministic)
    # ------------------------------------------------------------------

    def _pick_starting_point(
        self,
        ctx: RepoContext,
        arch: ArchResult,
        doc: DocResult,
    ) -> str:
        if doc.setup_instructions_present and ctx.doc_files:
            readme = next(
                (f for f in ctx.doc_files if "README" in f.upper()), None
            )
            if readme:
                return f"Read {readme} first to understand the project purpose and setup."

        if arch.entry_points:
            return (
                f"Open {arch.entry_points[0]} to trace how the application "
                "starts and what it registers."
            )

        return "Start by exploring the top-level directory structure to orient yourself."

    def _suggest_first_contribution(
        self,
        ctx: RepoContext,
        arch: ArchResult,
        dep: DepResult,
    ) -> tuple[str, str]:
        """Return (contribution_description, reason) — deterministic."""
        test_files = [f for f in ctx.file_tree
                      if "test" in f.lower() or "spec" in f.lower()]
        if len(test_files) < 3 and arch.modules:
            module_stems = {Path(m.path).stem for m in arch.modules}
            tested_stems = {
                Path(f).stem.replace(".test", "").replace(".spec", "")
                for f in test_files
            }
            untested = module_stems - tested_stems
            if untested:
                target = sorted(untested)[0]
                matching_module = next(
                    (m for m in arch.modules if Path(m.path).stem == target),
                    arch.modules[0],
                )
                return (
                    f"Write a unit test for `{matching_module.path}` — "
                    f"it currently has no test coverage.",
                    "Adding tests is a low-risk, high-value contribution: "
                    "it requires understanding the module's contract without "
                    "changing any production behaviour. It also gives you "
                    "confidence that your future changes don't break anything.",
                )

        if "controllers" in " ".join(ctx.file_tree).lower():
            return (
                "Add a new read-only endpoint (e.g. GET /tasks/stats or GET /health) "
                "following the existing Controller → Service pattern.",
                "Read-only endpoints have no side effects and follow the existing "
                "code pattern exactly. The risk of breaking existing functionality "
                "is minimal, and you'll practice the full stack of the codebase.",
            )

        first_module = arch.modules[0] if arch.modules else None
        if first_module:
            return (
                f"Add input validation to `{first_module.path}` using the "
                "project's existing validation patterns.",
                "Improving input validation is a contained, testable change "
                "that doesn't alter business logic and is easy to code-review.",
            )

        return (
            "Fix a documentation gap identified in the analysis "
            "(e.g. add setup instructions or an API reference section).",
            "Documentation changes are low-risk and help the next new developer "
            "get started faster. They are also a great way to deepen your "
            "understanding of the codebase.",
        )
