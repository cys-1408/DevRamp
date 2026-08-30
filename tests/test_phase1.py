"""
Tests for Phase 1 of DevRamp.

Covers:
- GET /api/health
- POST /api/analyze with a valid repository path
- POST /api/analyze with a path that does not exist
- POST /api/analyze with a path that is a file, not a directory
- RepositoryScanner unit tests (language detection, manifest detection, etc.)
"""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from backend.main import app
from backend.analyzers.repo_scanner import RepositoryScanner

# ---------------------------------------------------------------------------
# FastAPI test client
# ---------------------------------------------------------------------------

client = TestClient(app)


# ---------------------------------------------------------------------------
# Helper: create a temporary mini-repository for testing
# ---------------------------------------------------------------------------

def make_temp_repo() -> str:
    """
    Create a temporary directory that looks like a small project and return
    its absolute path as a string.
    """
    tmp = tempfile.mkdtemp(prefix="devramp_test_repo_")
    root = Path(tmp)

    # Root-level files
    (root / "README.md").write_text("# Test Project\n\nA test repository.", encoding="utf-8")
    (root / "package.json").write_text('{"name":"test","version":"1.0.0"}', encoding="utf-8")
    (root / "tsconfig.json").write_text('{"compilerOptions":{}}', encoding="utf-8")
    (root / ".env.example").write_text("PORT=3000", encoding="utf-8")

    # src/ tree
    src = root / "src"
    src.mkdir()
    (src / "index.ts").write_text("console.log('hello');", encoding="utf-8")
    (src / "app.ts").write_text("export function createApp() {}", encoding="utf-8")
    (src / "utils.ts").write_text("export const noop = () => {};", encoding="utf-8")

    controllers = src / "controllers"
    controllers.mkdir()
    (controllers / "taskController.ts").write_text("export {};", encoding="utf-8")
    (controllers / "userController.ts").write_text("export {};", encoding="utf-8")

    services = src / "services"
    services.mkdir()
    (services / "taskService.ts").write_text("export {};", encoding="utf-8")

    # Python file to test multi-language detection
    (root / "scripts" ).mkdir()
    (root / "scripts" / "seed.py").write_text("print('seed')", encoding="utf-8")
    (root / "scripts" / "build.sh").write_text("#!/bin/bash\nnpm run build", encoding="utf-8")

    # docs/ directory
    docs = root / "docs"
    docs.mkdir()
    (docs / "api-reference.md").write_text("# API Reference", encoding="utf-8")

    # A directory that should be ignored
    node_modules = root / "node_modules"
    node_modules.mkdir()
    (node_modules / "lodash.js").write_text("module.exports={}", encoding="utf-8")

    pycache = root / "__pycache__"
    pycache.mkdir()
    (pycache / "module.cpython-311.pyc").write_bytes(b"\x00\x01")

    return tmp


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def temp_repo() -> str:
    return make_temp_repo()


# ---------------------------------------------------------------------------
# Health endpoint
# ---------------------------------------------------------------------------

class TestHealthEndpoint:
    def test_returns_200(self):
        response = client.get("/api/health")
        assert response.status_code == 200

    def test_returns_ok_status(self):
        response = client.get("/api/health")
        assert response.json() == {"status": "ok"}


# ---------------------------------------------------------------------------
# Analyze endpoint — valid repository
# ---------------------------------------------------------------------------

class TestAnalyzeEndpointValid:
    """
    Phase 1 endpoint tests.

    As of Phase 2, POST /api/analyze returns a FullAnalysisResult whose
    repo_overview section contains the fields previously at the top level.
    All assertions are now routed through data["repo_overview"].
    """

    def test_returns_200(self, temp_repo: str):
        response = client.post("/api/analyze/full", json={"repo_path": temp_repo})
        assert response.status_code == 200

    def test_response_is_json(self, temp_repo: str):
        response = client.post("/api/analyze/full", json={"repo_path": temp_repo})
        assert response.headers["content-type"].startswith("application/json")

    def test_root_path_in_response(self, temp_repo: str):
        response = client.post("/api/analyze/full", json={"repo_path": temp_repo})
        data = response.json()["repo_overview"]
        assert "root_path" in data
        assert Path(data["root_path"]).resolve() == Path(temp_repo).resolve()

    def test_total_files_is_positive(self, temp_repo: str):
        response = client.post("/api/analyze/full", json={"repo_path": temp_repo})
        data = response.json()["repo_overview"]
        assert data["total_files"] > 0

    def test_languages_detected(self, temp_repo: str):
        response = client.post("/api/analyze/full", json={"repo_path": temp_repo})
        data = response.json()["repo_overview"]
        assert "TypeScript" in data["languages"]
        assert "Python" in data["languages"]

    def test_manifest_files_detected(self, temp_repo: str):
        response = client.post("/api/analyze/full", json={"repo_path": temp_repo})
        data = response.json()["repo_overview"]
        manifests = data["manifest_files"]
        assert any("package.json" in m for m in manifests)
        assert any("tsconfig.json" in m for m in manifests)

    def test_entry_points_detected(self, temp_repo: str):
        response = client.post("/api/analyze/full", json={"repo_path": temp_repo})
        data = response.json()["repo_overview"]
        entry_points = data["entry_points"]
        assert any("index.ts" in e for e in entry_points)

    def test_doc_files_detected(self, temp_repo: str):
        response = client.post("/api/analyze/full", json={"repo_path": temp_repo})
        data = response.json()["repo_overview"]
        docs = data["doc_files"]
        assert any("README.md" in d for d in docs)

    def test_node_modules_excluded(self, temp_repo: str):
        response = client.post("/api/analyze/full", json={"repo_path": temp_repo})
        data = response.json()["repo_overview"]
        tree = data["file_tree"]
        assert not any("node_modules" in f for f in tree)

    def test_pycache_excluded(self, temp_repo: str):
        response = client.post("/api/analyze/full", json={"repo_path": temp_repo})
        data = response.json()["repo_overview"]
        tree = data["file_tree"]
        assert not any("__pycache__" in f for f in tree)

    def test_readme_snippet_present(self, temp_repo: str):
        response = client.post("/api/analyze/full", json={"repo_path": temp_repo})
        data = response.json()["repo_overview"]
        assert "readme_snippet" in data
        assert "Test Project" in data["readme_snippet"]

    def test_top_level_dirs_present(self, temp_repo: str):
        response = client.post("/api/analyze/full", json={"repo_path": temp_repo})
        data = response.json()["repo_overview"]
        assert "src" in data["top_level_dirs"]

    def test_file_tree_uses_forward_slashes(self, temp_repo: str):
        response = client.post("/api/analyze/full", json={"repo_path": temp_repo})
        data = response.json()["repo_overview"]
        for path in data["file_tree"]:
            assert "\\" not in path, f"Backslash found in tree path: {path!r}"


# ---------------------------------------------------------------------------
# Analyze endpoint — error cases
# ---------------------------------------------------------------------------

class TestAnalyzeEndpointErrors:
    def test_nonexistent_path_returns_400(self):
        response = client.post(
            "/api/analyze/full",
            json={"repo_path": "/this/path/absolutely/does/not/exist/devramp_xyz"},
        )
        assert response.status_code == 400

    def test_nonexistent_path_has_detail(self):
        response = client.post(
            "/api/analyze/full",
            json={"repo_path": "/this/path/absolutely/does/not/exist/devramp_xyz"},
        )
        assert "detail" in response.json()
        assert "does not exist" in response.json()["detail"]

    def test_file_path_returns_400(self, temp_repo: str):
        # Pass a file path instead of a directory.
        file_path = str(Path(temp_repo) / "README.md")
        response = client.post("/api/analyze/full", json={"repo_path": file_path})
        assert response.status_code == 400

    def test_file_path_error_mentions_directory(self, temp_repo: str):
        file_path = str(Path(temp_repo) / "README.md")
        response = client.post("/api/analyze/full", json={"repo_path": file_path})
        assert "not a directory" in response.json()["detail"]

    def test_empty_body_returns_422(self):
        response = client.post("/api/analyze/full", json={})
        assert response.status_code == 422

    def test_missing_repo_path_field_returns_422(self):
        response = client.post("/api/analyze/full", json={"path": "/some/path"})
        assert response.status_code == 422


# ---------------------------------------------------------------------------
# RepositoryScanner unit tests
# ---------------------------------------------------------------------------

class TestRepositoryScanner:
    """
    Unit tests for RepositoryScanner.

    Each test that needs a temporary directory creates one with
    tempfile.mkdtemp() and cleans it up in a try/finally block, avoiding
    the pytest tmp_path fixture which has permission issues on this system.
    """

    def setup_method(self):
        self.scanner = RepositoryScanner()

    def test_raises_on_nonexistent_path(self):
        with pytest.raises(ValueError, match="does not exist"):
            self.scanner.scan("/nonexistent/path/devramp_test")

    def test_raises_on_file_path(self):
        d = Path(tempfile.mkdtemp(prefix="dr_test_"))
        try:
            f = d / "somefile.txt"
            f.write_text("hello")
            with pytest.raises(ValueError, match="not a directory"):
                self.scanner.scan(str(f))
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_language_detection(self):
        d = Path(tempfile.mkdtemp(prefix="dr_test_"))
        try:
            (d / "a.py").write_text("x=1")
            (d / "b.py").write_text("y=2")
            (d / "c.ts").write_text("let z=3;")
            ctx = self.scanner.scan(str(d))
            assert ctx.languages["Python"] == 2
            assert ctx.languages["TypeScript"] == 1
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_extension_counting(self):
        d = Path(tempfile.mkdtemp(prefix="dr_test_"))
        try:
            (d / "a.py").write_text("x=1")
            (d / "b.py").write_text("y=2")
            ctx = self.scanner.scan(str(d))
            assert ctx.extensions[".py"] == 2
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_manifest_detection(self):
        d = Path(tempfile.mkdtemp(prefix="dr_test_"))
        try:
            (d / "package.json").write_text("{}")
            (d / "requirements.txt").write_text("fastapi\n")
            ctx = self.scanner.scan(str(d))
            assert any("package.json" in m for m in ctx.manifest_files)
            assert any("requirements.txt" in m for m in ctx.manifest_files)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_entry_point_detection(self):
        d = Path(tempfile.mkdtemp(prefix="dr_test_"))
        try:
            src = d / "src"
            src.mkdir()
            (src / "main.py").write_text("print('hi')")
            ctx = self.scanner.scan(str(d))
            assert any("main.py" in e for e in ctx.entry_points)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_readme_read(self):
        d = Path(tempfile.mkdtemp(prefix="dr_test_"))
        try:
            (d / "README.md").write_text("# Hello World")
            ctx = self.scanner.scan(str(d))
            assert "Hello World" in ctx.readme_content
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_ignored_dirs_excluded(self):
        d = Path(tempfile.mkdtemp(prefix="dr_test_"))
        try:
            (d / "main.py").write_text("x=1")
            nm = d / "node_modules"
            nm.mkdir()
            (nm / "lib.js").write_text("module.exports={}")
            ctx = self.scanner.scan(str(d))
            assert not any("node_modules" in f for f in ctx.file_tree)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_total_files_excludes_ignored_dirs(self):
        d = Path(tempfile.mkdtemp(prefix="dr_test_"))
        try:
            (d / "main.py").write_text("x=1")
            nm = d / "node_modules"
            nm.mkdir()
            (nm / "lib.js").write_text("module.exports={}")
            ctx = self.scanner.scan(str(d))
            # Only main.py should be counted.
            assert ctx.total_files == 1
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_file_tree_forward_slashes(self):
        d = Path(tempfile.mkdtemp(prefix="dr_test_"))
        try:
            sub = d / "src"
            sub.mkdir()
            (sub / "app.py").write_text("x=1")
            ctx = self.scanner.scan(str(d))
            for path in ctx.file_tree:
                assert "\\" not in path, f"Backslash in tree path: {path!r}"
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_doc_files_in_docs_dir(self):
        d = Path(tempfile.mkdtemp(prefix="dr_test_"))
        try:
            docs = d / "docs"
            docs.mkdir()
            (docs / "guide.md").write_text("# Guide")
            ctx = self.scanner.scan(str(d))
            assert any("guide.md" in doc for doc in ctx.doc_files)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_readme_truncated_to_4000_chars(self):
        d = Path(tempfile.mkdtemp(prefix="dr_test_"))
        try:
            (d / "README.md").write_text("x" * 10_000)
            ctx = self.scanner.scan(str(d))
            assert len(ctx.readme_content) <= 4_000
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_scan_to_overview_returns_overview(self):
        d = Path(tempfile.mkdtemp(prefix="dr_test_"))
        try:
            (d / "main.py").write_text("x=1")
            overview = self.scanner.scan_to_overview(str(d))
            assert overview.total_files == 1
            assert "readme_snippet" in type(overview).model_fields
        finally:
            shutil.rmtree(d, ignore_errors=True)
