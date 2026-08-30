"""
RepositoryScanner — Phase 1 analysis module.

Walks a local repository directory tree, collects structural metadata, and
returns a RepoContext.  No LLM calls are made here.
"""

from __future__ import annotations

import os
from pathlib import Path

from backend.models import RepoContext, RepoOverviewResult

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

# Directories that are never useful for developer-onboarding analysis.
IGNORED_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        "node_modules",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".venv",
        "venv",
        ".env",
        "env",
        "dist",
        "build",
        ".next",
        ".nuxt",
        "out",
        "target",           # Rust / Maven
        ".idea",
        ".vscode",
        "coverage",
        ".nyc_output",
        "htmlcov",
        "eggs",
        ".eggs",
        "*.egg-info",
    }
)

# Known manifest / project-definition files (basename only, case-sensitive).
MANIFEST_BASENAMES: frozenset[str] = frozenset(
    {
        "package.json",
        "package-lock.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "pyproject.toml",
        "setup.py",
        "setup.cfg",
        "requirements.txt",
        "requirements-dev.txt",
        "Pipfile",
        "Pipfile.lock",
        "go.mod",
        "go.sum",
        "Cargo.toml",
        "Cargo.lock",
        "pom.xml",
        "build.gradle",
        "build.gradle.kts",
        "Gemfile",
        "Gemfile.lock",
        "composer.json",
        "Makefile",
        "CMakeLists.txt",
        "docker-compose.yml",
        "docker-compose.yaml",
        "Dockerfile",
        ".env.example",
        ".env.sample",
        "tsconfig.json",
        "jest.config.js",
        "jest.config.ts",
        "vitest.config.ts",
        "eslint.config.js",
        "eslint.config.ts",
        ".eslintrc.json",
        ".eslintrc.js",
        "prettier.config.js",
        ".prettierrc",
        "pyproject.toml",
    }
)

# Likely application entry-point filenames (basename only).
ENTRY_POINT_BASENAMES: frozenset[str] = frozenset(
    {
        "main.py",
        "app.py",
        "server.py",
        "run.py",
        "manage.py",       # Django
        "wsgi.py",
        "asgi.py",
        "index.ts",
        "index.js",
        "index.tsx",
        "main.ts",
        "main.js",
        "main.tsx",
        "app.ts",
        "app.js",
        "app.tsx",
        "server.ts",
        "server.js",
        "Program.cs",
        "main.go",
        "main.rs",
        "Main.java",
        "Application.java",
    }
)

# Extension → language name mapping.
EXTENSION_LANGUAGE_MAP: dict[str, str] = {
    ".py":    "Python",
    ".pyi":   "Python",
    ".js":    "JavaScript",
    ".mjs":   "JavaScript",
    ".cjs":   "JavaScript",
    ".jsx":   "JavaScript",
    ".ts":    "TypeScript",
    ".tsx":   "TypeScript",
    ".mts":   "TypeScript",
    ".cts":   "TypeScript",
    ".go":    "Go",
    ".rs":    "Rust",
    ".java":  "Java",
    ".kt":    "Kotlin",
    ".kts":   "Kotlin",
    ".cs":    "C#",
    ".cpp":   "C++",
    ".cc":    "C++",
    ".cxx":   "C++",
    ".c":     "C",
    ".h":     "C/C++ Header",
    ".hpp":   "C++ Header",
    ".rb":    "Ruby",
    ".php":   "PHP",
    ".swift": "Swift",
    ".scala": "Scala",
    ".r":     "R",
    ".R":     "R",
    ".sh":    "Shell",
    ".bash":  "Shell",
    ".zsh":   "Shell",
    ".ps1":   "PowerShell",
    ".html":  "HTML",
    ".htm":   "HTML",
    ".css":   "CSS",
    ".scss":  "SCSS",
    ".sass":  "Sass",
    ".less":  "Less",
    ".sql":   "SQL",
    ".md":    "Markdown",
    ".mdx":   "Markdown",
    ".yaml":  "YAML",
    ".yml":   "YAML",
    ".json":  "JSON",
    ".toml":  "TOML",
    ".xml":   "XML",
    ".tf":    "Terraform",
    ".tfvars":"Terraform",
    ".dart":  "Dart",
    ".vue":   "Vue",
    ".svelte":"Svelte",
    ".ex":    "Elixir",
    ".exs":   "Elixir",
    ".clj":   "Clojure",
    ".lua":   "Lua",
    ".hs":    "Haskell",
    ".ml":    "OCaml",
    ".mli":   "OCaml",
    ".fs":    "F#",
    ".fsx":   "F#",
    ".jl":    "Julia",
    ".nim":   "Nim",
    ".zig":   "Zig",
    ".proto": "Protobuf",
    ".graphql":"GraphQL",
    ".gql":   "GraphQL",
}

# Documentation-related basenames and directory names.
DOC_BASENAMES: frozenset[str] = frozenset(
    {
        "README.md",
        "README.rst",
        "README.txt",
        "README",
        "CHANGELOG.md",
        "CHANGELOG.rst",
        "CHANGELOG.txt",
        "CONTRIBUTING.md",
        "CONTRIBUTING.rst",
        "CODE_OF_CONDUCT.md",
        "LICENSE",
        "LICENSE.md",
        "LICENSE.txt",
        "SECURITY.md",
        "ARCHITECTURE.md",
        "AGENTS.md",
    }
)

DOC_DIRS: frozenset[str] = frozenset({"docs", "doc", "documentation", "wiki"})

# Hard cap on the number of file-tree entries to avoid overwhelming the LLM.
FILE_TREE_CAP = 200

# README content is truncated to this many characters before being stored.
README_MAX_CHARS = 4_000

# README content snippet (for RepoOverviewResult preview).
README_SNIPPET_CHARS = 500


# ---------------------------------------------------------------------------
# Public interface
# ---------------------------------------------------------------------------

class RepositoryScanner:
    """Scans a local repository directory and produces a RepoContext."""

    def scan(self, repo_path: str) -> RepoContext:
        """
        Scan *repo_path* and return a populated RepoContext.

        Raises
        ------
        ValueError
            If the path does not exist or is not a directory.
        """
        root = self._validate_path(repo_path)
        return self._build_context(root)

    def scan_to_overview(self, repo_path: str) -> RepoOverviewResult:
        """Convenience wrapper: scan and convert to a RepoOverviewResult."""
        ctx = self.scan(repo_path)
        return _context_to_overview(ctx)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _validate_path(repo_path: str) -> Path:
        path = Path(repo_path).expanduser().resolve()
        if not path.exists():
            raise ValueError(f"Path does not exist: {repo_path!r}")
        if not path.is_dir():
            raise ValueError(f"Path is not a directory: {repo_path!r}")
        return path

    def _build_context(self, root: Path) -> RepoContext:
        file_tree: list[str] = []
        total_files = 0
        extension_counts: dict[str, int] = {}
        manifest_files: list[str] = []
        entry_points: list[str] = []
        doc_files: list[str] = []

        # Top-level directories (excluding hidden and ignored ones).
        top_level_dirs = self._get_top_level_dirs(root)

        # Walk the tree.
        for abs_path, rel_path, basename, ext in self._walk(root):
            total_files += 1

            # Extension tracking.
            if ext:
                extension_counts[ext] = extension_counts.get(ext, 0) + 1

            # Categorise the file.
            if basename in MANIFEST_BASENAMES:
                manifest_files.append(rel_path)

            if basename in ENTRY_POINT_BASENAMES:
                entry_points.append(rel_path)

            if self._is_doc_file(abs_path, rel_path, basename):
                doc_files.append(rel_path)

            # File tree (capped).
            if len(file_tree) < FILE_TREE_CAP:
                file_tree.append(rel_path)

        # Derive language counts from extension counts.
        languages = _extensions_to_languages(extension_counts)

        # Read the primary README.
        readme_content = self._read_readme(root, doc_files)

        return RepoContext(
            root_path=str(root),
            file_tree=sorted(file_tree),
            total_files=total_files,
            languages=dict(sorted(languages.items(), key=lambda x: -x[1])),
            extensions=dict(sorted(extension_counts.items(), key=lambda x: -x[1])),
            top_level_dirs=top_level_dirs,
            manifest_files=sorted(manifest_files),
            entry_points=sorted(entry_points),
            readme_content=readme_content,
            doc_files=sorted(doc_files),
        )

    @staticmethod
    def _get_top_level_dirs(root: Path) -> list[str]:
        dirs: list[str] = []
        try:
            for item in sorted(root.iterdir()):
                if item.is_dir() and item.name not in IGNORED_DIRS and not item.name.startswith("."):
                    dirs.append(item.name)
        except PermissionError:
            pass
        return dirs

    def _walk(
        self, root: Path
    ):
        """
        Yield (abs_path, rel_path, basename, extension) for every file
        under *root*, skipping ignored directories.
        """
        for dirpath, dirnames, filenames in os.walk(root, topdown=True, onerror=self._walk_error):
            # Prune ignored directories in-place (modifies os.walk's traversal).
            dirnames[:] = [
                d for d in dirnames
                if d not in IGNORED_DIRS and not d.startswith(".")
            ]
            dirnames.sort()  # deterministic order

            for filename in sorted(filenames):
                abs_path = Path(dirpath) / filename
                try:
                    rel_path = str(abs_path.relative_to(root)).replace("\\", "/")
                except ValueError:
                    continue
                ext = abs_path.suffix.lower()
                yield abs_path, rel_path, filename, ext

    @staticmethod
    def _walk_error(error: OSError) -> None:
        # Silently skip unreadable directories/files.
        pass

    @staticmethod
    def _is_doc_file(abs_path: Path, rel_path: str, basename: str) -> bool:
        if basename in DOC_BASENAMES:
            return True
        # Files inside known doc directories.
        parts = Path(rel_path).parts
        if len(parts) > 1 and parts[0] in DOC_DIRS:
            return True
        # Any .md / .rst / .txt file at the repo root level.
        if len(parts) == 1 and abs_path.suffix.lower() in {".md", ".rst", ".txt"}:
            return True
        return False

    @staticmethod
    def _read_readme(root: Path, doc_files: list[str]) -> str:
        # Priority: README.md > README.rst > README.txt > README
        priority = ["README.md", "README.rst", "README.txt", "README"]
        for candidate in priority:
            readme_path = root / candidate
            if readme_path.is_file():
                try:
                    content = readme_path.read_text(encoding="utf-8", errors="replace")
                    return content[:README_MAX_CHARS]
                except OSError:
                    pass
        return ""


# ---------------------------------------------------------------------------
# Conversion helpers
# ---------------------------------------------------------------------------

def _extensions_to_languages(ext_counts: dict[str, int]) -> dict[str, int]:
    """Aggregate extension counts into language counts."""
    lang_counts: dict[str, int] = {}
    for ext, count in ext_counts.items():
        language = EXTENSION_LANGUAGE_MAP.get(ext)
        if language:
            lang_counts[language] = lang_counts.get(language, 0) + count
    return lang_counts


def _context_to_overview(ctx: RepoContext) -> RepoOverviewResult:
    return RepoOverviewResult(
        root_path=ctx.root_path,
        total_files=ctx.total_files,
        languages=ctx.languages,
        extensions=ctx.extensions,
        top_level_dirs=ctx.top_level_dirs,
        manifest_files=ctx.manifest_files,
        entry_points=ctx.entry_points,
        doc_files=ctx.doc_files,
        file_tree=ctx.file_tree,
        readme_snippet=ctx.readme_content[:README_SNIPPET_CHARS],
    )
