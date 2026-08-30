"""
AnalysisPipeline — orchestrates all DevRamp analysis modules.

Phase 1: run_phase1() — RepositoryScanner only, returns RepoOverviewResult.
Phase 2: run()        — full synchronous pipeline, returns FullAnalysisResult.
Phase 3: stream()     — async generator; yields AnalysisEvent objects one by
                        one as each module completes, suitable for SSE.
Phase 5: All three LLM-enrichable analyzers now receive the shared LLMClient
         instance.  DocumentationAnalyzer constructor updated to accept llm.
"""

from __future__ import annotations

import asyncio
import logging

from backend.analyzers.architecture import ArchitectureAnalyzer
from backend.analyzers.dependencies import DependencyAnalyzer
from backend.analyzers.documentation import DocumentationAnalyzer
from backend.analyzers.repo_scanner import RepositoryScanner
from backend.analyzers.roadmap import RoadmapGenerator
from backend.llm_client import LLMClient
from backend.models import (
    AnalysisEvent,
    FullAnalysisResult,
    RepoOverviewResult,
)

logger = logging.getLogger("devramp.pipeline")


class AnalysisPipeline:
    """Orchestrates the DevRamp analysis modules."""

    def __init__(self) -> None:
        self._scanner = RepositoryScanner()
        self._llm     = LLMClient()
        self._arch    = ArchitectureAnalyzer(llm=self._llm)
        self._dep     = DependencyAnalyzer()
        self._doc     = DocumentationAnalyzer(llm=self._llm)
        self._roadmap = RoadmapGenerator(llm=self._llm)

    # ------------------------------------------------------------------
    # Phase 1 (preserved for backwards compatibility)
    # ------------------------------------------------------------------

    def run_phase1(self, repo_path: str) -> RepoOverviewResult:
        """
        Phase 1: scan the repository and return a structured overview.
        No LLM calls are made.

        Raises
        ------
        ValueError
            Propagated from RepositoryScanner when the path is invalid.
        """
        return self._scanner.scan_to_overview(repo_path)

    # ------------------------------------------------------------------
    # Phase 2: full synchronous pipeline (used by tests + run() callers)
    # ------------------------------------------------------------------

    def run(self, repo_path: str) -> FullAnalysisResult:
        """
        Run the complete analysis pipeline synchronously.

        Execution order:
          1. RepositoryScanner  → RepoContext
          2. ArchitectureAnalyzer
          3. DependencyAnalyzer
          4. DocumentationAnalyzer
          5. RoadmapGenerator

        Raises
        ------
        ValueError
            If the repo path is invalid.
        """
        logger.info("Pipeline.run started for: %r", repo_path)

        ctx      = self._scanner.scan(repo_path)
        overview = self._scanner.scan_to_overview(repo_path)

        logger.info("Step 2/5 — ArchitectureAnalyzer")
        arch = self._arch.analyze(ctx)

        logger.info("Step 3/5 — DependencyAnalyzer")
        dep = self._dep.analyze(ctx)

        logger.info("Step 4/5 — DocumentationAnalyzer")
        doc = self._doc.analyze(ctx)

        logger.info("Step 5/5 — RoadmapGenerator")
        roadmap = self._roadmap.generate(ctx, arch, dep, doc)

        logger.info("Pipeline.run complete.")
        return FullAnalysisResult(
            repo_overview=overview,
            architecture=arch,
            dependencies=dep,
            documentation=doc,
            roadmap=roadmap,
        )

    # ------------------------------------------------------------------
    # Phase 3: async streaming generator
    # ------------------------------------------------------------------

    async def stream(self, repo_path: str):
        """
        Async generator that yields AnalysisEvent objects one by one
        as each analysis module completes.

        Each blocking module call is offloaded to a thread via
        asyncio.to_thread() so the FastAPI event loop is never blocked.

        Yields
        ------
        AnalysisEvent
            Five events on success (repo_overview → architecture →
            dependencies → documentation → roadmap), or a single error
            event if any step raises.

        The generator never raises; it always yields an error event
        instead so the HTTP stream closes cleanly.
        """
        logger.info("Pipeline.stream started for: %r", repo_path)

        try:
            # ----------------------------------------------------------
            # Step 1 — RepositoryScanner (no LLM, still offloaded for
            # consistency so the loop is never blocked by filesystem I/O)
            # ----------------------------------------------------------
            logger.info("Stream step 1/5 — RepositoryScanner")
            ctx = await asyncio.to_thread(self._scanner.scan, repo_path)
            overview = await asyncio.to_thread(self._scanner.scan_to_overview, repo_path)

            yield AnalysisEvent(
                type="repo_overview",
                status="complete",
                data=overview.model_dump(),
            )

            # ----------------------------------------------------------
            # Step 2 — ArchitectureAnalyzer
            # ----------------------------------------------------------
            logger.info("Stream step 2/5 — ArchitectureAnalyzer")
            arch = await asyncio.to_thread(self._arch.analyze, ctx)

            yield AnalysisEvent(
                type="architecture",
                status="complete",
                data=arch.model_dump(),
            )

            # ----------------------------------------------------------
            # Step 3 — DependencyAnalyzer
            # ----------------------------------------------------------
            logger.info("Stream step 3/5 — DependencyAnalyzer")
            dep = await asyncio.to_thread(self._dep.analyze, ctx)

            yield AnalysisEvent(
                type="dependencies",
                status="complete",
                data=dep.model_dump(),
            )

            # ----------------------------------------------------------
            # Step 4 — DocumentationAnalyzer
            # ----------------------------------------------------------
            logger.info("Stream step 4/5 — DocumentationAnalyzer")
            doc = await asyncio.to_thread(self._doc.analyze, ctx)

            yield AnalysisEvent(
                type="documentation",
                status="complete",
                data=doc.model_dump(),
            )

            # ----------------------------------------------------------
            # Step 5 — RoadmapGenerator
            # ----------------------------------------------------------
            logger.info("Stream step 5/5 — RoadmapGenerator")
            roadmap = await asyncio.to_thread(
                self._roadmap.generate, ctx, arch, dep, doc
            )

            yield AnalysisEvent(
                type="roadmap",
                status="complete",
                data=roadmap.model_dump(),
            )

            logger.info("Pipeline.stream complete.")

        except ValueError as exc:
            # Path validation errors — surface the message to the client.
            logger.warning("Invalid repo path during stream: %s", exc)
            yield AnalysisEvent(
                type="error",
                status="error",
                data={"message": str(exc)},
            )

        except Exception as exc:
            # Unexpected errors — log internally, do not leak stack traces.
            logger.exception("Unexpected error during stream")
            yield AnalysisEvent(
                type="error",
                status="error",
                data={"message": "An unexpected error occurred during analysis."},
            )
