"""
DependencyAnalyzer — Phase 2 analysis module.

Analyzes:
- Package manifests (package.json, pyproject.toml, requirements.txt, go.mod,
  Cargo.toml, pom.xml) for external dependencies.
- File tree structure for internal module relationships.
- Import patterns to identify central/pivotal modules.

All analysis is deterministic — no LLM required.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from backend.models import DepResult, DependencyChain, RepoContext

# ---------------------------------------------------------------------------
# Manifest parsers
# ---------------------------------------------------------------------------

def _parse_package_json(root: Path, rel_path: str) -> tuple[list[str], list[str]]:
    """Return (runtime_deps, dev_deps) from a package.json file."""
    path = root / rel_path
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return [], []

    runtime = [
        f"{name}@{ver}"
        for name, ver in data.get("dependencies", {}).items()
    ]
    dev = [
        f"{name}@{ver}"
        for name, ver in data.get("devDependencies", {}).items()
    ]
    return runtime, dev


def _parse_requirements_txt(root: Path, rel_path: str) -> tuple[list[str], list[str]]:
    """Return (deps, []) from a requirements.txt file."""
    path = root / rel_path
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except Exception:
        return [], []

    deps: list[str] = []
    for line in lines:
        line = line.strip()
        if line and not line.startswith("#") and not line.startswith("-"):
            deps.append(line)
    return deps, []


def _parse_pyproject_toml(root: Path, rel_path: str) -> tuple[list[str], list[str]]:
    """Return (deps, dev_deps) from pyproject.toml (simple regex, no toml lib needed)."""
    path = root / rel_path
    try:
        content = path.read_text(encoding="utf-8")
    except Exception:
        return [], []

    deps: list[str] = []
    dev_deps: list[str] = []

    # [project] dependencies = [...]
    dep_block = re.search(
        r'\[project\][^[]*?dependencies\s*=\s*\[(.*?)\]',
        content,
        re.DOTALL,
    )
    if dep_block:
        for m in re.finditer(r'"([^"]+)"', dep_block.group(1)):
            deps.append(m.group(1))

    # [project.optional-dependencies] dev = [...]
    dev_block = re.search(
        r'\[tool\.poetry\.dev-dependencies\](.*?)(?=\[|$)',
        content,
        re.DOTALL,
    )
    if dev_block:
        for m in re.finditer(r'(\S+)\s*=', dev_block.group(1)):
            dev_deps.append(m.group(1))

    return deps, dev_deps


def _parse_go_mod(root: Path, rel_path: str) -> tuple[list[str], list[str]]:
    """Return (deps, []) from go.mod."""
    path = root / rel_path
    try:
        content = path.read_text(encoding="utf-8")
    except Exception:
        return [], []

    deps: list[str] = []
    in_require = False
    for line in content.splitlines():
        line = line.strip()
        if line.startswith("require ("):
            in_require = True
            continue
        if in_require:
            if line == ")":
                in_require = False
                continue
            parts = line.split()
            if parts:
                deps.append(parts[0])
        elif line.startswith("require "):
            parts = line.split()
            if len(parts) >= 2:
                deps.append(parts[1])
    return deps, []


# ---------------------------------------------------------------------------
# Internal relationship detection
# ---------------------------------------------------------------------------

_IMPORT_PATTERNS = [
    # TypeScript/JavaScript: import { X } from "./foo" or import X from "../bar"
    re.compile(r'(?:import|from)\s+["\'](\.[./\w-]+)["\']'),
    # Python: from .foo import bar or import foo.bar
    re.compile(r'from\s+(\.[\w.]+)\s+import'),
]

def _extract_imports_from_file(path: Path) -> list[str]:
    """Return a list of relative import targets found in a source file."""
    try:
        content = path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return []

    imports: list[str] = []
    for pattern in _IMPORT_PATTERNS:
        imports.extend(pattern.findall(content))
    return imports


# ---------------------------------------------------------------------------
# Analyzer
# ---------------------------------------------------------------------------

class DependencyAnalyzer:
    """Analyzes package manifests and file structure for dependency information."""

    def analyze(self, ctx: RepoContext) -> DepResult:
        root = Path(ctx.root_path)

        external_deps, dev_deps = self._collect_external_deps(root, ctx.manifest_files)
        internal_relationships = self._collect_internal_relationships(root, ctx.file_tree)
        patterns = self._detect_patterns(ctx, internal_relationships)
        central_modules = self._find_central_modules(internal_relationships, ctx.file_tree)

        return DepResult(
            external_deps=external_deps,
            dev_deps=dev_deps,
            internal_relationships=internal_relationships,
            patterns_detected=patterns,
            central_modules=central_modules,
        )

    # ------------------------------------------------------------------

    @staticmethod
    def _collect_external_deps(
        root: Path,
        manifest_files: list[str],
    ) -> tuple[list[str], list[str]]:
        runtime: list[str] = []
        dev: list[str] = []

        for rel in manifest_files:
            basename = Path(rel).name
            if basename == "package.json":
                r, d = _parse_package_json(root, rel)
                runtime.extend(r)
                dev.extend(d)
            elif basename == "requirements.txt":
                r, d = _parse_requirements_txt(root, rel)
                runtime.extend(r)
                dev.extend(d)
            elif basename == "pyproject.toml":
                r, d = _parse_pyproject_toml(root, rel)
                runtime.extend(r)
                dev.extend(d)
            elif basename == "go.mod":
                r, d = _parse_go_mod(root, rel)
                runtime.extend(r)
                dev.extend(d)

        return runtime, dev

    @staticmethod
    def _collect_internal_relationships(
        root: Path,
        file_tree: list[str],
    ) -> list[DependencyChain]:
        """
        Scan source files for relative imports and build a list of
        DependencyChain entries.  Limited to the first 50 files to
        keep analysis fast.
        """
        source_extensions = {".ts", ".tsx", ".js", ".jsx", ".py", ".go", ".rs"}
        chains: list[DependencyChain] = []
        seen: set[tuple[str, str]] = set()

        for rel_path in file_tree[:50]:
            path = root / rel_path
            ext = path.suffix.lower()
            if ext not in source_extensions:
                continue

            imports = _extract_imports_from_file(path)
            for imp in imports:
                # Normalise: resolve the import relative to the file's dir
                file_dir = Path(rel_path).parent
                target = str((file_dir / imp).as_posix()).lstrip("/")
                from_name = Path(rel_path).stem
                to_name = Path(imp).stem.lstrip(".")

                key = (rel_path, target)
                if key in seen or not to_name:
                    continue
                seen.add(key)

                chains.append(DependencyChain(
                    from_module=rel_path,
                    to_module=target,
                    relationship="imports",
                ))

        return chains

    @staticmethod
    def _detect_patterns(
        ctx: RepoContext,
        chains: list[DependencyChain],
    ) -> list[str]:
        patterns: list[str] = []

        tree_lower = " ".join(ctx.file_tree).lower()

        has_controllers = any(
            seg in tree_lower
            for seg in ("controllers/", "controller/", "handlers/")
        )
        has_services = any(
            seg in tree_lower
            for seg in ("services/", "service/", "usecases/")
        )
        has_repos = any(
            seg in tree_lower
            for seg in ("repositories/", "repository/", "repos/", "dal/")
        )

        if has_controllers and has_services and has_repos:
            patterns.append("Controller → Service → Repository")
        elif has_controllers and has_services:
            patterns.append("Controller → Service")
        elif has_services and has_repos:
            patterns.append("Service → Repository")

        # Detect middleware chain
        if any("middleware" in f for f in ctx.file_tree):
            patterns.append("Middleware pipeline")

        # Detect monorepo-style packages
        if "packages/" in tree_lower or "apps/" in tree_lower:
            patterns.append("Monorepo structure")

        return patterns if patterns else ["Flat / single-layer"]

    @staticmethod
    def _find_central_modules(
        chains: list[DependencyChain],
        file_tree: list[str],
    ) -> list[str]:
        """Return file paths that are imported by the most other files."""
        import_counts: dict[str, int] = {}
        for chain in chains:
            import_counts[chain.to_module] = import_counts.get(chain.to_module, 0) + 1

        # Keep only files that actually exist in the tree (fuzzy match by stem)
        tree_stems = {Path(f).stem: f for f in file_tree}
        central: list[tuple[int, str]] = []
        for target, count in import_counts.items():
            stem = Path(target).stem
            actual = tree_stems.get(stem)
            if actual and count >= 2:
                central.append((count, actual))

        central.sort(reverse=True)
        return [path for _, path in central[:5]]
