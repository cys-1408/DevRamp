"""
ArchitectureAnalyzer — Phase 2 analysis module.

Analyzes the RepoContext to identify:
- Application type (REST API, CLI, library, web app, etc.)
- Architecture pattern (MVC, Controller-Service-Repository, etc.)
- Entry points
- Major modules and their responsibilities
- High-level application flow

Phase 5: LLM enrichment
-----------------------
When a real LLM provider is configured, the deterministic heuristics run
first to produce a complete, valid result.  The LLM then enriches two
natural-language fields:

  - ModuleInfo.responsibility  — per-module description
  - ArchResult.flow_summary    — overall request/action flow

All structured/typed fields (app_type, architecture_pattern, tech_stack,
entry_points, module paths) remain deterministic and are NEVER replaced
by LLM output.

If the LLM is unavailable or returns a non-useful response, the
deterministic result is used unchanged.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

from backend.llm_client import LLMClient, is_llm_response
from backend.models import ArchResult, ModuleInfo, RepoContext
from backend.prompt_loader import load_prompt

logger = logging.getLogger("devramp.architecture")

# ---------------------------------------------------------------------------
# Heuristic configuration
# ---------------------------------------------------------------------------

# Directory names that indicate a Controller-Service-Repository pattern.
_CONTROLLER_DIRS = {"controllers", "controller", "handlers", "handler", "routes", "routers"}
_SERVICE_DIRS    = {"services", "service", "usecases", "usecase", "use_cases", "domain"}
_REPO_DIRS       = {"repositories", "repository", "repos", "repo", "dal", "data", "dao"}
_MIDDLEWARE_DIRS = {"middleware", "middlewares", "interceptors"}
_MODEL_DIRS      = {"models", "model", "entities", "entity", "schemas", "schema", "types"}

# Framework fingerprints: map a package name (from manifest or imports) to a
# display name.
_FRAMEWORK_FINGERPRINTS: dict[str, str] = {
    "express":    "Express",
    "fastapi":    "FastAPI",
    "flask":      "Flask",
    "django":     "Django",
    "fastify":    "Fastify",
    "koa":        "Koa",
    "nestjs":     "@nestjs/core",
    "spring":     "Spring Boot",
    "gin":        "Gin",
    "fiber":      "Fiber",
    "rails":      "Rails",
    "next":       "Next.js",
    "nuxt":       "Nuxt",
    "react":      "React",
    "vue":        "Vue",
    "angular":    "@angular/core",
    "svelte":     "Svelte",
    "uvicorn":    "uvicorn",
    "starlette":  "Starlette",
    "tornado":    "Tornado",
    "aiohttp":    "aiohttp",
}

_APP_TYPE_PATTERNS: list[tuple[str, str]] = [
    # (indicator substring in file tree / manifest, app_type label)
    ("controllers",        "REST API"),
    ("routes",             "REST API"),
    ("handlers",           "REST API"),
    ("express",            "REST API"),
    ("fastapi",            "REST API"),
    ("flask",              "REST API"),
    ("django",             "Web Application"),
    ("next",               "Full-Stack Web Application"),
    ("react",              "Frontend SPA"),
    ("vue",                "Frontend SPA"),
    ("angular",            "Frontend SPA"),
    ("cli",                "CLI Tool"),
    ("bin",                "CLI Tool"),
    ("cmd",                "CLI Tool"),
    ("lib",                "Library / Package"),
    ("pkg",                "Library / Package"),
]

# Maximum number of files to send in a single module-responsibility prompt.
_MAX_FILES_IN_PROMPT = 6
# Maximum files to include in the full tree sent to LLM prompts.
_MAX_TREE_IN_PROMPT = 40


# ---------------------------------------------------------------------------
# Analyzer
# ---------------------------------------------------------------------------

class ArchitectureAnalyzer:
    """Analyzes repository structure to infer application architecture."""

    def __init__(self, llm: LLMClient | None = None) -> None:
        self._llm = llm or LLMClient()

    def analyze(self, ctx: RepoContext) -> ArchResult:
        """
        Analyze *ctx* and return an ArchResult.

        Step 1 — Deterministic analysis (always runs, always produces a
                  complete valid result).
        Step 2 — Optional LLM enrichment of natural-language fields.

        Structured/typed fields are NEVER replaced by LLM output.
        """
        # ------------------------------------------------------------------
        # Step 1: Deterministic analysis
        # ------------------------------------------------------------------
        app_type = self._detect_app_type(ctx)
        arch_pattern = self._detect_arch_pattern(ctx)
        tech_stack = self._detect_tech_stack(ctx)
        modules = self._extract_modules(ctx)
        flow_summary = self._build_flow_summary(ctx, arch_pattern, modules)

        # ------------------------------------------------------------------
        # Step 2: Optional LLM enrichment
        # ------------------------------------------------------------------
        modules = self._enrich_module_responsibilities(ctx, app_type, arch_pattern, modules)
        flow_summary = self._enrich_flow_summary(
            ctx, app_type, arch_pattern, tech_stack, modules, flow_summary
        )

        return ArchResult(
            app_type=app_type,
            architecture_pattern=arch_pattern,
            entry_points=ctx.entry_points,
            modules=modules,
            flow_summary=flow_summary,
            tech_stack=tech_stack,
        )

    # ------------------------------------------------------------------
    # LLM enrichment helpers
    # ------------------------------------------------------------------

    def _enrich_module_responsibilities(
        self,
        ctx: RepoContext,
        app_type: str,
        arch_pattern: str,
        modules: list[ModuleInfo],
    ) -> list[ModuleInfo]:
        """
        Use the LLM to improve per-module responsibility descriptions.

        Sends one prompt per module but only for modules whose names are
        meaningful (skips generic utility/test/docs modules where the
        deterministic description is already sufficient).
        """
        enrichable_suffixes = {
            "controller", "service", "repository", "repo",
            "middleware", "handler", "route", "router",
            "model", "schema", "entity", "usecase",
        }

        enriched: list[ModuleInfo] = []
        tree_snippet = "\n".join(ctx.file_tree[:_MAX_TREE_IN_PROMPT])

        for module in modules:
            name_lower = module.name.lower()
            should_enrich = any(s in name_lower for s in enrichable_suffixes)

            if not should_enrich:
                enriched.append(module)
                continue

            # Gather sibling files in the same directory for context.
            module_dir = str(Path(module.path).parent) if "." in module.name else module.path
            nearby_files = [
                f for f in ctx.file_tree
                if f.startswith(module_dir + "/") or module_dir == "."
            ][:_MAX_FILES_IN_PROMPT]

            prompt = load_prompt(
                "module_responsibility",
                module_path=module.path,
                arch_pattern=arch_pattern,
                app_type=app_type,
                file_list="\n".join(nearby_files) or module.path,
                file_tree=tree_snippet,
            )

            try:
                llm_text = self._llm.complete(prompt)
            except Exception as exc:
                logger.warning("LLM call failed for module %r: %s", module.name, exc)
                llm_text = ""

            if is_llm_response(llm_text):
                # Trim to a single sentence and reasonable length.
                sentence = llm_text.strip().split("\n")[0].strip()
                if sentence and len(sentence) <= 200:
                    enriched.append(ModuleInfo(
                        name=module.name,
                        path=module.path,
                        responsibility=sentence,
                    ))
                    logger.debug("LLM enriched responsibility for %r", module.name)
                    continue

            # Fallback: keep deterministic responsibility.
            enriched.append(module)

        return enriched

    def _enrich_flow_summary(
        self,
        ctx: RepoContext,
        app_type: str,
        arch_pattern: str,
        tech_stack: list[str],
        modules: list[ModuleInfo],
        deterministic_summary: str,
    ) -> str:
        """
        Use the LLM to produce a richer flow summary.

        Falls back to *deterministic_summary* if the LLM is unavailable.
        """
        modules_summary = "\n".join(
            f"  {m.name} ({m.path}): {m.responsibility}"
            for m in modules[:8]
        )

        prompt = load_prompt(
            "flow_summary",
            app_type=app_type,
            arch_pattern=arch_pattern,
            tech_stack=", ".join(tech_stack[:5]) or "unknown",
            entry_points=", ".join(ctx.entry_points[:3]) or "unknown",
            modules_summary=modules_summary or "  (no modules detected)",
        )

        try:
            llm_text = self._llm.complete(prompt)
        except Exception as exc:
            logger.warning("LLM call failed for flow_summary: %s", exc)
            llm_text = ""

        if is_llm_response(llm_text):
            cleaned = llm_text.strip()
            if cleaned and len(cleaned) > 20:
                logger.debug("LLM enriched flow_summary")
                return cleaned

        return deterministic_summary

    # ------------------------------------------------------------------
    # Detection helpers (all deterministic — unchanged from Phase 2)
    # ------------------------------------------------------------------

    def _detect_app_type(self, ctx: RepoContext) -> str:
        tree_lower = " ".join(ctx.file_tree).lower()
        manifest_lower = " ".join(ctx.manifest_files).lower()
        combined = tree_lower + " " + manifest_lower

        for indicator, label in _APP_TYPE_PATTERNS:
            if indicator in combined:
                return label

        # Fallback: guess from primary language
        primary = next(iter(ctx.languages), "")
        if primary in ("Python", "Go", "Rust", "C", "C++"):
            return "Backend Service"
        if primary in ("TypeScript", "JavaScript"):
            return "Node.js Application"
        return "Software Project"

    @staticmethod
    def _detect_arch_pattern(ctx: RepoContext) -> str:
        dirs = {Path(f).parts[0] if "/" not in f else f.split("/")[0]
                for f in ctx.file_tree}
        # Also look at second-level dirs for monorepos
        second_level = {
            f.split("/")[1]
            for f in ctx.file_tree
            if f.count("/") >= 1
        }
        all_dirs = dirs | second_level

        has_controllers = bool(all_dirs & _CONTROLLER_DIRS)
        has_services    = bool(all_dirs & _SERVICE_DIRS)
        has_repos       = bool(all_dirs & _REPO_DIRS)

        if has_controllers and has_services and has_repos:
            return "Controller → Service → Repository"
        if has_controllers and has_services:
            return "Controller → Service"
        if has_controllers:
            return "MVC / Routes + Controllers"
        if has_services and has_repos:
            return "Service → Repository"

        # Check for clean architecture signals
        all_dirs_lower = {d.lower() for d in all_dirs}
        if "domain" in all_dirs_lower or "usecases" in all_dirs_lower:
            return "Clean Architecture"

        return "Modular / Layered"

    def _detect_tech_stack(self, ctx: RepoContext) -> list[str]:
        stack: list[str] = []
        tree_str = " ".join(ctx.file_tree).lower()
        manifest_str = " ".join(ctx.manifest_files).lower()

        # Languages
        for lang in ctx.languages:
            stack.append(lang)

        # Frameworks from manifest content
        for key, display in _FRAMEWORK_FINGERPRINTS.items():
            if key in tree_str or key in manifest_str:
                if display not in stack:
                    stack.append(display)

        # Read package.json for framework signals
        pkg_json_path = next(
            (m for m in ctx.manifest_files if m.endswith("package.json")),
            None,
        )
        if pkg_json_path:
            stack.extend(self._parse_pkg_json_stack(ctx.root_path, pkg_json_path))

        # Deduplicate preserving order
        seen: set[str] = set()
        result: list[str] = []
        for item in stack:
            if item not in seen:
                seen.add(item)
                result.append(item)
        return result

    @staticmethod
    def _parse_pkg_json_stack(root: str, pkg_json_rel: str) -> list[str]:
        """Read package.json and extract framework names from dependencies."""
        import json

        path = Path(root) / pkg_json_rel
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return []

        all_deps: dict[str, str] = {}
        all_deps.update(data.get("dependencies", {}))
        all_deps.update(data.get("devDependencies", {}))

        found: list[str] = []
        for pkg_name in all_deps:
            for key, display in _FRAMEWORK_FINGERPRINTS.items():
                if key in pkg_name.lower() and display not in found:
                    found.append(display)
        return found

    def _extract_modules(self, ctx: RepoContext) -> list[ModuleInfo]:
        """
        Build a list of ModuleInfo from the file tree.

        Groups files by their parent directory and creates one ModuleInfo
        entry per significant directory/layer.
        """
        dir_files: dict[str, list[str]] = {}
        for rel_path in ctx.file_tree:
            parts = rel_path.split("/")
            if len(parts) == 1:
                key = rel_path
            else:
                if parts[0] in ("src", "lib", "app") and len(parts) > 2:
                    key = "/".join(parts[:2])
                else:
                    key = parts[0]
            dir_files.setdefault(key, []).append(rel_path)

        modules: list[ModuleInfo] = []
        seen_names: set[str] = set()

        for key, files in sorted(dir_files.items()):
            module_name = Path(key).name
            if module_name in seen_names:
                continue
            seen_names.add(module_name)

            responsibility = self._infer_responsibility(module_name, files)
            if responsibility:
                modules.append(ModuleInfo(
                    name=module_name,
                    path=key,
                    responsibility=responsibility,
                ))

        return modules

    @staticmethod
    def _infer_responsibility(name: str, files: list[str]) -> str:
        """Return a deterministic responsibility string for a module name."""
        n = name.lower()

        if n in _CONTROLLER_DIRS or "controller" in n:
            return "Handles HTTP requests, validates input, delegates to services."
        if n in _SERVICE_DIRS or "service" in n:
            return "Contains business logic and orchestrates data operations."
        if n in _REPO_DIRS or "repositor" in n:
            return "Abstracts data access and persistence operations."
        if n in _MIDDLEWARE_DIRS or "middleware" in n:
            return "Cross-cutting concerns: logging, auth, error handling."
        if n in _MODEL_DIRS or n in {"models", "model", "types", "entities"}:
            return "Defines data structures, interfaces, and domain types."
        if n in {"utils", "util", "helpers", "helper", "shared", "common"}:
            return "Shared utility functions used across the codebase."
        if n in {"config", "configuration", "settings"}:
            return "Application configuration and environment management."
        if n in {"tests", "test", "__tests__", "spec"}:
            return "Automated tests for the application."
        if n in {"docs", "doc", "documentation"}:
            return "Project documentation."
        if n in {"scripts", "script"}:
            return "Build, deployment, and maintenance scripts."

        # Named entry-point files
        if n in {"index.ts", "index.js", "main.ts", "main.js", "main.py",
                 "app.ts", "app.py", "app.js"}:
            return "Application entry point — bootstraps and starts the server."

        # Fallback: capitalise and describe generically
        if files:
            ext = Path(files[0]).suffix
            if ext in (".ts", ".js", ".py", ".go"):
                return f"Source module: {name}."
        return ""

    def _build_flow_summary(
        self,
        ctx: RepoContext,
        arch_pattern: str,
        modules: list[ModuleInfo],
    ) -> str:
        """Produce a deterministic human-readable flow description."""
        module_names = [m.name for m in modules]

        if arch_pattern == "Controller → Service → Repository":
            return (
                "HTTP Request → Middleware (logging/error handling) "
                "→ Controller (route handling, input validation) "
                "→ Service (business logic) "
                "→ Repository (data access) → Response"
            )
        if arch_pattern == "Controller → Service":
            return (
                "HTTP Request → Controller (routing + validation) "
                "→ Service (business logic) → Response"
            )
        if arch_pattern == "Service → Repository":
            return (
                "Service layer orchestrates business logic "
                "→ Repository layer handles data access → Response"
            )

        primary_lang = next(iter(ctx.languages), "unknown")
        return (
            f"A {primary_lang} application with "
            f"{len(module_names)} identified module(s): "
            f"{', '.join(module_names[:5])}{'...' if len(module_names) > 5 else ''}."
        )
