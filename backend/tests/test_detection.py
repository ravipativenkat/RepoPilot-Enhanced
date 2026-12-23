import json
from pathlib import Path

import pytest

from app.completeness.checks import evaluate
from app.detectors.engine import apply_overrides, detect_project
from app.repository.automation import build_recommendations
from app.repository.generators import (
    build_contributing,
    build_env_example,
    build_gitignore,
    build_license,
    build_readme,
)
from app.security.scanner import parse_patch_added_lines


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def test_detect_react_vite_typescript_project(tmp_path):
    _write(tmp_path / "package.json", json.dumps({
        "name": "web-dashboard",
        "description": "Dashboard UI",
        "dependencies": {"react": "^18.2.0", "react-dom": "^18.2.0"},
        "devDependencies": {"vite": "^5.0.0", "typescript": "^5.4.0", "vitest": "^1.5.0"},
        "scripts": {"dev": "vite", "test": "vitest"},
    }))
    _write(tmp_path / "tsconfig.json", "{}")
    _write(tmp_path / "src" / "main.tsx", "export const App = () => null;\n")
    _write(tmp_path / "src" / "App.tsx", "export const App = () => null;\n")
    _write(tmp_path / "src" / "main.test.tsx", "test('renders', () => {});\n")
    _write(tmp_path / "index.html", "<html></html>")

    detection = detect_project(tmp_path)

    assert detection["primary_language"] == "TypeScript"
    names = {f["name"] for f in detection["frameworks"]}
    assert {"React", "Vite", "TypeScript", "Vitest"} <= names
    assert "npm" in detection["dependency_managers"]
    assert "Frontend Application" in detection["project_types"]
    assert detection["tests"]["has_tests"] is True
    assert detection["git"]["is_repo"] is False
    assert "git_not_initialized" in {i["code"] for i in detection["config_issues"]}


def test_detect_python_fastapi_with_uv_and_pytest(tmp_path):
    _write(tmp_path / "pyproject.toml", """
[project]
name = "demo-api"
description = "Demo service"
dependencies = ["fastapi>=0.115", "uvicorn[standard]>=0.30"]

[tool.pytest.ini_options]
testpaths = ["tests"]

[tool.ruff]
line-length = 100
""")
    _write(tmp_path / "uv.lock", "version = 1\n")
    _write(tmp_path / "service" / "main.py", "from fastapi import FastAPI\napp = FastAPI()\n")
    _write(tmp_path / "tests" / "test_service.py", "def test_ok():\n    assert 1 == 1\n")

    detection = detect_project(tmp_path)

    assert detection["primary_language"] == "Python"
    names = {f["name"] for f in detection["frameworks"]}
    assert {"FastAPI", "pytest", "Ruff"} <= names
    assert detection["dependency_managers"] == ["uv"]
    assert detection["lockfiles"] == ["uv.lock"]
    assert detection["documentation"]["readme"] is None
    assert detection["manifest_meta"]["python"]["name"] == "demo-api"


def test_detect_go_and_rust(tmp_path):
    go_dir = tmp_path / "goapp"
    _write(go_dir / "go.mod", "module example.com/goapp\n\ngo 1.22\n\nrequire github.com/gin-gonic/gin v1.9.1\n")
    _write(go_dir / "main.go", "package main\nfunc main() {}\n")
    detection = detect_project(go_dir)
    assert detection["primary_language"] == "Go"
    assert "Go modules" in detection["dependency_managers"]

    rust_dir = tmp_path / "rustapp"
    _write(rust_dir / "Cargo.toml", '[package]\nname = "rustapp"\nversion = "0.1.0"\n[dependencies]\nserde = "1"\n')
    _write(rust_dir / "src" / "main.rs", "fn main() {}\n")
    detection = detect_project(rust_dir)
    assert detection["primary_language"] == "Rust"
    assert "Cargo" in detection["dependency_managers"]


def test_detect_empty_directory(tmp_path):
    detection = detect_project(tmp_path)
    assert detection["primary_language"] is None
    assert detection["project_types"] == ["Unknown / Empty"]
    assert detection["frameworks"] == []
    evaluate_result = evaluate(detection)
    assert 0 <= evaluate_result["score"] <= 100


def test_gitignore_generation_and_merge_preserves_existing():
    detection = {"languages": [{"name": "Python"}], "primary_language": "Python"}
    content, added = build_gitignore(detection)
    assert ".env" in content.splitlines()
    assert "!.env.example" in content.splitlines()
    assert "__pycache__/" in content.splitlines()
    assert "node_modules/" not in content.splitlines()
    assert "__pycache__/" in added

    existing = "node_modules/\n.env\n# my custom rules\ncustom-output/\n"
    merged, added_entries = build_gitignore({"languages": [{"name": "JavaScript"}]}, existing)
    lines = merged.splitlines()
    assert "custom-output/" in lines
    assert lines.count("node_modules/") == 1
    assert lines.count(".env") == 1
    assert "__pycache__/" not in merged
    assert "coverage/" in added_entries

    merged_again, added_again = build_gitignore(
        {"languages": [{"name": "JavaScript"}]}, merged
    )
    assert added_again == []
    assert merged_again == merged.rstrip() + "\n"


def test_gitignore_js_and_ts_do_not_duplicate_node_section():
    content, _ = build_gitignore({"languages": [{"name": "TypeScript"}, {"name": "JavaScript"}]})
    assert content.count("node_modules/") == 1


def test_readme_uses_real_stack_and_commands(tmp_path):
    _write(tmp_path / "package.json", json.dumps({
        "name": "shop-ui",
        "dependencies": {"react": "^18.0.0"},
        "devDependencies": {"vite": "^5.0.0"},
        "scripts": {"dev": "vite", "test": "vitest run"},
    }))
    _write(tmp_path / "src" / "App.jsx", "export default function App() { return null; }\n")
    _write(tmp_path / "src" / "App.test.jsx", "test('x', () => {});\n")
    detection = detect_project(tmp_path)

    readme = build_readme("shop-ui", "Shop front end", detection)

    assert readme.startswith("# shop-ui")
    assert "Shop front end" in readme
    assert "React" in readme
    assert "npm install" in readme
    assert "npm run dev" in readme
    assert "npm test" in readme
    assert "src/" in readme
    contributing = build_contributing("shop-ui")
    assert "Contributing to shop-ui" in contributing


def test_license_templates():
    mit = build_license("MIT", "Ada Lovelace", year=2030)
    assert "Copyright (c) 2030 Ada Lovelace" in mit
    assert "MIT License" in mit
    bsd = build_license("BSD-3-Clause", "")
    assert "The project authors" in bsd
    with pytest.raises(ValueError):
        build_license("NOT-A-LICENSE", "Someone")


def test_env_example_contains_names_only_never_values(tmp_path):
    # Synthetic credential-shaped values are assembled at runtime, never stored in the test source.
    db_value = "postgres://user:" + "topsecretvalue" + "@host/db"
    stripe_value = "sk" + "_live_" + "supersecret123456"
    _write(tmp_path / ".env", f"DATABASE_URL={db_value}\nSTRIPE_SECRET_KEY={stripe_value}\n")
    _write(tmp_path / "settings.py", "import os\nurl = os.environ.get('DATABASE_URL')\nkey = os.getenv('API_BASE_URL')\n")
    detection = detect_project(tmp_path)
    content, added = build_env_example(detection, tmp_path)
    assert "DATABASE_URL=" in content
    assert "API_BASE_URL=" in content
    assert "STRIPE_SECRET_KEY=" in content
    for line in content.splitlines():
        if "=" in line and not line.startswith("#"):
            assert line.split("=", 1)[1] == "", f"value leaked for line: {line}"
    assert "topsecretvalue" not in content
    assert "supersecret" not in content
    assert set(added) >= {"DATABASE_URL", "API_BASE_URL", "STRIPE_SECRET_KEY"}

    existing = "# keep me\nDATABASE_URL=\n"
    merged, missing = build_env_example(detection, tmp_path, existing)
    assert merged.startswith("# keep me")
    assert "API_BASE_URL" in missing
    assert "DATABASE_URL" not in missing


def test_completeness_score_math_matches_breakdown():
    detection = {
        "git": {"is_repo": True, "user_configured": True, "has_commits": True},
        "documentation": {"readme": "README.md", "license": None, "contributing": None, "docs_dir": False,
                          "security_policy": None, "changelog": None},
        "tests": {"has_tests": False, "test_files": 0},
        "gitignore": {"present": True, "covers_env": True},
        "env_files": {"present": [], "examples": [], "tracked": []},
        "ci": {"github_actions": False, "gitlab_ci": False, "circleci": False, "jenkins": False, "azure_pipelines": False},
        "env_vars": [],
        "languages": [{"name": "Python"}],
        "frameworks": [],
        "dependency_managers": ["pip"],
        "manifests_found": ["requirements.txt"],
        "lockfiles": [],
        "config_issues": [],
        "structure": {"code_files": 4, "file_count": 10},
    }
    result = evaluate(detection)
    applicable = [i for i in result["items"] if i["category"] != "not_applicable"]
    expected_earned = sum(i["weight"] for i in applicable if i["present"])
    expected_possible = sum(i["weight"] for i in applicable)
    assert result["earned"] == expected_earned
    assert result["possible"] == expected_possible
    assert result["score"] == round(100 * expected_earned / expected_possible)
    missing = {i["id"] for i in applicable if not i["present"]}
    assert {"tests", "lockfile", "license", "linter"} <= missing
    assert result["counts"]["missing_required"] == 0
    assert evaluate({})["score"] == 0


def test_overrides_replace_detection_values():
    detection = {"primary_language": "Python", "languages": [{"name": "Python", "confidence": 0.9, "files": 3}],
                 "frameworks": [{"name": "FastAPI"}], "dependency_managers": ["pip"]}
    merged = apply_overrides(detection, {"primary_language": "Go", "frameworks": ["Gin"], "dependency_managers": ["Go modules"], "notes": "mixed"})
    assert merged["primary_language"] == "Go"
    assert merged["languages"][0]["name"] == "Go"
    assert merged["frameworks"] == [{"name": "Gin", "category": "User confirmed", "confidence": 1.0, "evidence": ["user override"]}]
    assert merged["dependency_managers"] == ["Go modules"]
    assert merged["notes"] == "mixed"
    assert detection["primary_language"] == "Python"


def test_recommendations_follow_detected_issues():
    detection = {
        "documentation": {"docs_dir": False, "license": None, "contributing": None, "readme": None},
        "structure": {"file_count": 2},
        "config_issues": [
            {"code": "git_not_initialized", "severity": "warning", "message": "x"},
            {"code": "readme_missing", "severity": "warning", "message": "x"},
            {"code": "gitignore_missing", "severity": "warning", "message": "x"},
            {"code": "tests_missing", "severity": "warning", "message": "x"},
        ],
    }
    ids = [r["id"] for r in build_recommendations(detection)]
    assert ids == ["init_git", "add_gitignore", "add_readme", "add_tests"]


def test_parse_patch_added_lines():
    patch = (
        "diff --git a/app.py b/app.py\n"
        "--- a/app.py\n"
        "+++ b/app.py\n"
        "@@ -10,2 +10,3 @@ def f():\n"
        " context\n"
        "-old line\n"
        "+first new line\n"
        "+second new line\n"
        "diff --git a/new.py b/new.py\n"
        "--- /dev/null\n"
        "+++ b/new.py\n"
        "@@ -0,0 +1,2 @@\n"
        "+alpha\n"
        "+beta\n"
    )
    rows = parse_patch_added_lines(patch)
    assert rows == [("app.py", 11, "first new line"), ("app.py", 12, "second new line"), ("new.py", 1, "alpha"), ("new.py", 2, "beta")]
