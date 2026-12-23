"""Project detection: languages, frameworks, dependency managers and repository signals."""

import json
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from app.detectors.scan import LOCKFILES, TreeScan, scan_tree
from app.repository.git import GitService

EXTENSION_LANGUAGES = {
    "py": "Python", "js": "JavaScript", "jsx": "JavaScript", "mjs": "JavaScript", "cjs": "JavaScript",
    "ts": "TypeScript", "tsx": "TypeScript", "go": "Go", "rs": "Rust", "java": "Java",
    "c": "C", "h": "C", "cpp": "C++", "cc": "C++", "hpp": "C++", "cs": "C#", "php": "PHP",
    "html": "HTML", "css": "CSS", "scss": "CSS", "dart": "Dart", "kt": "Kotlin", "kts": "Kotlin",
    "rb": "Ruby", "swift": "Swift",
}
IGNORED_EXTENSIONS = {"md", "txt", "json", "yml", "yaml", "toml", "lock", "png", "jpg", "jpeg", "gif", "svg", "ico", "pdf", "zip"}

TEST_DIR_NAMES = {"tests", "test", "__tests__", "spec", "e2e"}
TEST_FILE_PATTERNS = (
    re.compile(r"(^|/)test_[^/]+\.py$"),
    re.compile(r"(^|/)[^/]+_test\.py$"),
    re.compile(r"(^|/)[^/]+\.(test|spec)\.[jt]sx?$"),
    re.compile(r"(^|/)conftest\.py$"),
)

ENV_PATTERNS = (
    re.compile(r"os\.environ(?:\.get)?\(\s*['\"]([A-Z][A-Z0-9_]{2,})['\"]"),
    re.compile(r"os\.getenv\(\s*['\"]([A-Z][A-Z0-9_]{2,})['\"]"),
    re.compile(r"process\.env\.([A-Z][A-Z0-9_]{2,})"),
    re.compile(r"process\.env\[\s*['\"]([A-Z][A-Z0-9_]{2,})['\"]\s*\]"),
    re.compile(r"import\.meta\.env\.([A-Z][A-Z0-9_]{2,})"),
)


@dataclass(frozen=True)
class FrameworkSig:
    name: str
    ecosystem: str
    deps: tuple[str, ...] = ()
    files: tuple[str, ...] = ()
    category: str = "Framework"


FRAMEWORK_SIGNATURES: tuple[FrameworkSig, ...] = (
    FrameworkSig("FastAPI", "Python", ("fastapi",), category="Web API"),
    FrameworkSig("Django", "Python", ("django",), category="Web App"),
    FrameworkSig("Flask", "Python", ("flask",), category="Web API"),
    FrameworkSig("Streamlit", "Python", ("streamlit",), category="Data App"),
    FrameworkSig("PyTorch", "Python", ("torch",), category="Machine Learning"),
    FrameworkSig("TensorFlow", "Python", ("tensorflow",), category="Machine Learning"),
    FrameworkSig("pandas", "Python", ("pandas",), category="Data Analysis"),
    FrameworkSig("pytest", "Python", ("pytest",), category="Testing"),
    FrameworkSig("Ruff", "Python", ("ruff",), category="Code Quality"),
    FrameworkSig("React", "JavaScript", ("react",), category="Frontend"),
    FrameworkSig("Next.js", "JavaScript", ("next",), category="Frontend"),
    FrameworkSig("Vue", "JavaScript", ("vue",), category="Frontend"),
    FrameworkSig("Nuxt", "JavaScript", ("nuxt",), category="Frontend"),
    FrameworkSig("Angular", "JavaScript", ("@angular/core",), category="Frontend"),
    FrameworkSig("Svelte", "JavaScript", ("svelte",), category="Frontend"),
    FrameworkSig("React Native", "JavaScript", ("react-native",), category="Mobile"),
    FrameworkSig("Express", "JavaScript", ("express",), category="Web API"),
    FrameworkSig("Fastify", "JavaScript", ("fastify",), category="Web API"),
    FrameworkSig("NestJS", "JavaScript", ("@nestjs/core",), category="Web API"),
    FrameworkSig("Vite", "JavaScript", ("vite",), category="Build Tool"),
    FrameworkSig("TypeScript", "TypeScript", ("typescript",), ("tsconfig.json",), category="Language Tooling"),
    FrameworkSig("Tailwind CSS", "JavaScript", ("tailwindcss",), category="Styling"),
    FrameworkSig("Jest", "JavaScript", ("jest",), category="Testing"),
    FrameworkSig("Vitest", "JavaScript", ("vitest",), category="Testing"),
    FrameworkSig("Playwright", "JavaScript", ("@playwright/test", "playwright"), category="Testing"),
    FrameworkSig("ESLint", "JavaScript", ("eslint",), category="Code Quality"),
    FrameworkSig("Prettier", "JavaScript", ("prettier",), category="Code Quality"),
)

FRAMEWORK_CATEGORIES_FOR_PROJECT_TYPE = {"Web API", "Web App", "Frontend", "Mobile", "Data App", "Machine Learning"}


def _read_text(path: Path, limit: int = 512_000) -> str:
    try:
        if path.stat().st_size > limit:
            return ""
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _dep_name(raw: str) -> str:
    name = raw.strip().strip("'\"").lower()
    name = re.split(r"[\s<>=!~;\[@]", name, maxsplit=1)[0]
    return name


def _parse_package_json(path: Path) -> tuple[list[str], dict]:
    deps: list[str] = []
    meta: dict = {}
    try:
        data = json.loads(_read_text(path) or "{}")
    except json.JSONDecodeError:
        return deps, meta
    for key in ("dependencies", "devDependencies", "peerDependencies"):
        section = data.get(key) or {}
        if isinstance(section, dict):
            deps.extend(_dep_name(k) for k in section)
    meta["name"] = data.get("name")
    meta["description"] = data.get("description")
    scripts = data.get("scripts") or {}
    if isinstance(scripts, dict):
        meta["scripts"] = {k: v for k, v in scripts.items() if k in ("dev", "start", "test", "build", "lint", "format")}
    return deps, meta


def _parse_pyproject(path: Path) -> tuple[list[str], dict]:
    deps: list[str] = []
    meta: dict = {}
    text = _read_text(path)
    if not text:
        return deps, meta
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return deps, meta
    project = data.get("project") or {}
    meta["name"] = project.get("name")
    meta["description"] = project.get("description")
    for raw in project.get("dependencies") or []:
        if isinstance(raw, str):
            deps.append(_dep_name(raw))
    for group in (project.get("optional-dependencies") or {}).values():
        for raw in group or []:
            if isinstance(raw, str):
                deps.append(_dep_name(raw))
    poetry = (data.get("tool") or {}).get("poetry") or {}
    if poetry.get("name") and not meta.get("name"):
        meta["name"] = poetry.get("name")
    for key in (poetry.get("dependencies") or {}):
        deps.append(_dep_name(key))
    for group in (poetry.get("group") or {}).values():
        for key in ((group or {}).get("dependencies") or {}):
            deps.append(_dep_name(key))
    if (data.get("tool") or {}).get("ruff") is not None:
        deps.append("ruff")
    if (data.get("tool") or {}).get("pytest") is not None:
        deps.append("pytest")
    if meta.get("description") is None and isinstance(poetry.get("description"), str):
        meta["description"] = poetry.get("description")
    return deps, meta


def _parse_requirements(path: Path) -> list[str]:
    deps = []
    for line in _read_text(path).splitlines():
        line = line.strip()
        if not line or line.startswith(("#", "-", "git+", "http")):
            continue
        name = _dep_name(line)
        if name:
            deps.append(name)
    return deps


def _parse_pipfile(path: Path) -> list[str]:
    deps: list[str] = []
    try:
        data = tomllib.loads(_read_text(path) or "")
    except tomllib.TOMLDecodeError:
        return deps
    for section in ("dev-packages", "packages"):
        deps.extend(_dep_name(k) for k in (data.get(section) or {}))
    return deps


def _parse_cargo(path: Path) -> tuple[list[str], dict]:
    deps: list[str] = []
    meta: dict = {}
    try:
        data = tomllib.loads(_read_text(path) or "")
    except tomllib.TOMLDecodeError:
        return deps, meta
    package = data.get("package") or {}
    meta["name"] = package.get("name")
    meta["description"] = package.get("description")
    for key in ("dependencies", "dev-dependencies", "build-dependencies"):
        deps.extend(_dep_name(k) for k in (data.get(key) or {}))
    return deps, meta


def _parse_composer(path: Path) -> list[str]:
    try:
        data = json.loads(_read_text(path) or "{}")
    except json.JSONDecodeError:
        return []
    deps: list[str] = []
    for key in ("require", "require-dev"):
        deps.extend(_dep_name(k) for k in (data.get(key) or {}))
    return deps


def _parse_pom(path: Path) -> list[str]:
    return [d.lower() for d in re.findall(r"<artifactId>([^<]+)</artifactId>", _read_text(path))]


def _parse_gradle(path: Path) -> list[str]:
    text = _read_text(path)
    deps = [d.lower() for d in re.findall(r"['\"][\w.\-]+:([\w.\-]+):", text)]
    if "com.android.application" in text:
        deps.append("android")
    if "org.springframework.boot" in text:
        deps.append("spring-boot")
    return deps


def _parse_go_mod(path: Path) -> list[str]:
    return [d.lower() for d in re.findall(r"^\s*(?:require\s+)?([\w.\-]+\.[\w.\-]+/[\w./\-]+)\s+v[\d.]+", _read_text(path), re.M)]


def _parse_pubspec(path: Path) -> list[str]:
    deps: list[str] = []
    in_deps = False
    for line in _read_text(path).splitlines():
        if re.match(r"^[a-z_]+:\s*$", line):
            in_deps = line.strip().startswith(("dependencies:", "dev_dependencies:"))
            if line.strip().startswith("flutter"):
                deps.append("flutter")
            continue
        if in_deps:
            m = re.match(r"^  ([a-z_][a-z0-9_]*):", line)
            if m:
                deps.append(m.group(1))
    return deps


def collect_dependencies(root: Path, manifests: list[str]) -> tuple[list[str], dict, list[str]]:
    """Return (dependency names, manifest metadata, manifest paths found)."""
    deps: list[str] = []
    meta: dict = {}
    found: list[str] = []
    for rel in manifests:
        path = root / rel
        name = path.name
        if name == "package.json":
            d, m = _parse_package_json(path)
            meta["node"] = m
        elif name == "pyproject.toml":
            d, m = _parse_pyproject(path)
            meta["python"] = m
        elif name.startswith("requirements") and name.endswith(".txt"):
            d = _parse_requirements(path)
        elif name == "Pipfile":
            d = _parse_pipfile(path)
        elif name == "Cargo.toml":
            d, m = _parse_cargo(path)
            meta["rust"] = m
        elif name == "composer.json":
            d = _parse_composer(path)
        elif name == "pom.xml":
            d = _parse_pom(path)
        elif name.startswith("build.gradle"):
            d = _parse_gradle(path)
        elif name == "go.mod":
            d = _parse_go_mod(path)
        elif name == "pubspec.yaml":
            d = _parse_pubspec(path)
        else:
            continue
        found.append(rel)
        deps.extend(d)
    unique = sorted(set(d for d in deps if d))
    return unique, meta, found


def detect_languages(tree: TreeScan) -> list[dict]:
    code_total = 0
    counts: dict[str, int] = {}
    for ext, count in tree.ext_counts.items():
        lang = EXTENSION_LANGUAGES.get(ext)
        if lang:
            counts[lang] = counts.get(lang, 0) + count
            code_total += count
    languages = []
    for lang, count in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
        share = count / code_total if code_total else 0
        languages.append({"name": lang, "files": count, "confidence": round(min(0.99, share), 2)})
    if not code_total:
        manifest_lang = {"pyproject.toml": "Python", "requirements.txt": "Python", "Pipfile": "Python",
                         "package.json": "JavaScript", "go.mod": "Go", "Cargo.toml": "Rust",
                         "pom.xml": "Java", "build.gradle": "Java", "composer.json": "PHP", "pubspec.yaml": "Dart"}
        for rel in tree.manifests:
            lang = manifest_lang.get(Path(rel).name)
            if lang:
                languages.append({"name": lang, "files": 0, "confidence": 0.6, "evidence": f"{rel} present"})
                break
    return languages


def detect_frameworks(deps: list[str], tree: TreeScan) -> list[dict]:
    dep_set = set(deps)
    basenames = {Path(p).name for p in tree.manifests} | {Path(p).name for p in tree.notable_paths}
    frameworks = []
    for sig in FRAMEWORK_SIGNATURES:
        evidence = []
        for dep in sig.deps:
            if dep in dep_set:
                evidence.append(f"dependency '{dep}' declared")
        for f in sig.files:
            if f in basenames:
                evidence.append(f"{f} present")
        if evidence:
            frameworks.append({"name": sig.name, "category": sig.category, "confidence": 0.95, "evidence": evidence})
    return frameworks


def detect_dependency_managers(root: Path, tree: TreeScan, languages: list[dict]) -> list[str]:
    managers: list[str] = []
    lock_by_name = {Path(rel).name: Path(rel) for rel in tree.lockfiles}
    manifest_names = {Path(rel).name for rel in tree.manifests}
    lang_names = {l["name"] for l in languages}

    def add(name: str) -> None:
        if name not in managers:
            managers.append(name)

    if "Python" in lang_names or manifest_names & {"pyproject.toml", "requirements.txt", "Pipfile", "setup.py"}:
        if "uv.lock" in lock_by_name:
            add("uv")
        elif "poetry.lock" in lock_by_name or _pyproject_has_poetry(root):
            add("Poetry")
        elif "pdm.lock" in lock_by_name:
            add("PDM")
        elif "Pipfile" in manifest_names:
            add("Pipenv")
        elif manifest_names & {"requirements.txt", "requirements-dev.txt"}:
            add("pip")
        elif "pyproject.toml" in manifest_names:
            add("pip")
    if {"JavaScript", "TypeScript"} & lang_names or "package.json" in manifest_names:
        for lock, mgr in (("pnpm-lock.yaml", "pnpm"), ("yarn.lock", "yarn"), ("bun.lockb", "bun"), ("bun.lock", "bun"), ("package-lock.json", "npm")):
            if lock in lock_by_name:
                add(mgr)
                break
        else:
            add("npm")
    if "Rust" in lang_names or "Cargo.toml" in manifest_names:
        add("Cargo")
    if "Go" in lang_names or "go.mod" in manifest_names:
        add("Go modules")
    if "PHP" in lang_names or "composer.json" in manifest_names:
        add("Composer")
    if "pom.xml" in manifest_names:
        add("Maven")
    if manifest_names & {"build.gradle", "build.gradle.kts"}:
        add("Gradle")
    if any(n.endswith(".csproj") for n in manifest_names):
        add("NuGet")
    if "pubspec.yaml" in manifest_names or "Dart" in lang_names:
        add("pub")
    return managers


def _pyproject_has_poetry(root: Path) -> bool:
    for rel in ("pyproject.toml",):
        text = _read_text(root / rel)
        if "[tool.poetry" in text:
            return True
    return False


def _find_env_vars(root: Path, tree: TreeScan, limit_files: int = 250) -> list[str]:
    found: set[str] = set()
    scanned = 0
    for rel in tree.notable_paths:
        if rel.endswith("/") or scanned >= limit_files:
            continue
        ext = Path(rel).suffix.lower().lstrip(".")
        if ext not in ("py", "js", "jsx", "ts", "tsx", "mjs", "cjs"):
            continue
        if any(part in ("tests", "test", "__tests__") for part in Path(rel).parts):
            continue
        path = root / rel
        try:
            if path.stat().st_size > 200_000:
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        scanned += 1
        for pattern in ENV_PATTERNS:
            for match in pattern.finditer(text):
                found.add(match.group(1))
                if len(found) >= 50:
                    return sorted(found)
    return sorted(found)


def detect_git(path: Path, git: GitService) -> dict:
    available = git.is_available()
    is_repo = available and git.is_repo(path)
    info = {
        "available": available,
        "is_repo": is_repo,
        "branch": None,
        "has_commits": False,
        "dirty": False,
        "changes": 0,
        "remotes": [],
        "user_configured": False,
        "user_name": None,
        "user_email": None,
        "last_commit": None,
    }
    if not is_repo:
        return info
    try:
        info["branch"] = git.current_branch(path)
        info["has_commits"] = git.has_commits(path)
        status = git.status_porcelain(path)
        info["changes"] = len(status)
        info["dirty"] = bool(status)
        info["remotes"] = git.remotes(path)
        user = git.check_user_config(path)
        info["user_configured"] = user["configured"]
        info["user_name"] = user["name"]
        info["user_email"] = user["email"]
        if info["has_commits"]:
            commits = git.log(path, limit=1)
            info["last_commit"] = commits[0] if commits else None
    except Exception as exc:  # git errors should never break detection
        info["error"] = str(exc)
    return info


def detect_docs(tree: TreeScan) -> dict:
    names = {Path(p).name.lower() for p in tree.notable_paths if not p.endswith("/")}
    paths_lower = [p.lower() for p in tree.notable_paths]

    def top_doc(*candidates: str) -> str | None:
        for p in tree.notable_paths:
            if "/" not in p.rstrip("/") and Path(p).name.lower() in candidates:
                return p
        return None

    return {
        "readme": top_doc("readme.md", "readme.rst", "readme.txt", "readme"),
        "license": top_doc("license", "license.md", "license.txt", "licence", "copying"),
        "contributing": top_doc("contributing.md", "contributing"),
        "changelog": top_doc("changelog.md", "changes.md", "history.md"),
        "code_of_conduct": top_doc("code_of_conduct.md", "code-of-conduct.md"),
        "security_policy": top_doc("security.md", "security.txt"),
        "docs_dir": any(p in ("docs/", "documentation/") for p in paths_lower),
        "all_markdown_docs": sum(1 for n in names if n.endswith(".md") or n.endswith(".rst")),
        "has_api_docs": any(p.startswith(("docs/api", "docs/api/")) for p in paths_lower),
    }


def detect_tests(tree: TreeScan, frameworks: list[dict]) -> dict:
    dirs = sorted(
        {p.split("/")[0] + "/" for p in tree.notable_paths if p.endswith("/") and p.split("/")[0].lower() in TEST_DIR_NAMES}
    )
    test_files = 0
    for p in tree.notable_paths:
        if p.endswith("/"):
            continue
        if any(pattern.search(p) for pattern in TEST_FILE_PATTERNS):
            test_files += 1
    tooling = [f["name"] for f in frameworks if f.get("category") == "Testing"]
    return {"has_tests": test_files > 0 or bool(dirs), "test_files": test_files, "test_dirs": dirs, "frameworks": tooling}


def detect_ci(tree: TreeScan) -> dict:
    paths = [p.lower() for p in tree.notable_paths]
    return {
        "github_actions": any(p.startswith(".github/workflows/") and p.endswith((".yml", ".yaml")) for p in paths),
        "gitlab_ci": ".gitlab-ci.yml" in paths,
        "circleci": any(p.startswith(".circleci/") for p in paths),
        "jenkins": "jenkinsfile" in paths,
        "azure_pipelines": "azure-pipelines.yml" in paths,
    }


def detect_gitignore(root: Path, tree: TreeScan) -> dict:
    names = [Path(p).name for p in tree.notable_paths if "/" not in p]
    present = ".gitignore" in names
    entries: list[str] = []
    covers_env = False
    if present:
        entries = [line.strip() for line in _read_text(root / ".gitignore").splitlines() if line.strip() and not line.strip().startswith("#")]
        covers_env = any(e in (".env", ".env*", ".env.*", "*.env", ".env*\n") for e in entries)
    return {"present": present, "entries_count": len(entries), "covers_env": covers_env, "entries": entries[:200]}


def detect_env_files(tree: TreeScan) -> dict:
    present, examples = [], []
    for p in tree.notable_paths:
        if p.endswith("/"):
            continue
        name = Path(p).name
        if "/" in p:
            continue
        if name == ".env" or (name.startswith(".env.") and name not in (".env.example", ".env.sample", ".env.template")):
            present.append(p)
        elif name in (".env.example", ".env.sample", ".env.template"):
            examples.append(p)
    return {"present": present, "examples": examples}


def detect_tooling(root: Path, tree: TreeScan, manifests_found: list[str]) -> dict:
    names = {Path(p).name for p in tree.notable_paths if not p.endswith("/")}
    configs = sorted(
        n for n in names
        if n in ("ruff.toml", ".ruff.toml", ".flake8", ".pre-commit-config.yaml", "setup.cfg", ".eslintrc",
                 ".eslintrc.js", ".eslintrc.json", ".eslintrc.cjs", "eslint.config.js", "eslint.config.mjs",
                 ".prettierrc", ".prettierrc.json", "prettier.config.js", ".editorconfig", ".stylelintrc",
                 "mypy.ini", ".pylintrc", "biome.json", "tsconfig.json", "rustfmt.toml", "clippy.toml")
    )
    return {"config_files": configs, "manifests": manifests_found}


def _issue(code: str, severity: str, message: str) -> dict:
    return {"code": code, "severity": severity, "message": message}


def build_config_issues(detection: dict, code_file_count: int) -> list[dict]:
    issues: list[dict] = []
    git = detection["git"]
    docs = detection["documentation"]
    tests = detection["tests"]
    ignore = detection["gitignore"]
    env = detection["env_files"]
    ci = detection["ci"]
    if not git["is_repo"]:
        issues.append(_issue("git_not_initialized", "warning", "Project is not a Git repository yet."))
    elif not git["user_configured"]:
        issues.append(_issue("git_user_missing", "warning", "Git user.name / user.email are not configured for this repository."))
    if not docs["readme"]:
        issues.append(_issue("readme_missing", "warning", "No README file was found."))
    if not ignore["present"]:
        issues.append(_issue("gitignore_missing", "warning", "No .gitignore file was found."))
    elif not ignore["covers_env"]:
        issues.append(_issue("gitignore_env_uncovered", "warning", ".gitignore does not exclude .env files."))
    for env_file in env["present"]:
        if env_file in env.get("tracked", []):
            issues.append(_issue("env_file_tracked", "critical", f"{env_file} is tracked by Git and may contain secrets."))
        else:
            issues.append(_issue("env_file_present", "info", f"{env_file} exists — make sure it stays untracked."))
    if code_file_count > 0 and not detection["manifests_found"]:
        issues.append(_issue("manifest_missing", "warning", "Source code found but no dependency manifest was detected."))
    if not tests["has_tests"]:
        issues.append(_issue("tests_missing", "warning", "No tests were detected."))
    if not docs["license"]:
        issues.append(_issue("license_missing", "info", "No LICENSE file was found."))
    if not any(ci.values()):
        issues.append(_issue("ci_missing", "info", "No continuous integration workflow was found."))
    if git["is_repo"] and not git["has_commits"]:
        issues.append(_issue("no_initial_commit", "info", "Repository has no commits yet."))
    return issues


def derive_project_types(languages: list[dict], frameworks: list[dict]) -> list[str]:
    types: list[str] = []
    cats = {f["category"] for f in frameworks}
    if "Web API" in cats and "Frontend" in cats:
        types.append("Full-stack Web App")
    elif "Frontend" in cats:
        types.append("Frontend Application")
    elif "Web API" in cats or "Web App" in cats:
        types.append("Web Application / API")
    if "Mobile" in cats:
        types.append("Mobile Application")
    if "Machine Learning" in cats:
        types.append("Machine Learning Project")
    if "Data App" in cats:
        types.append("Data Application")
    if "Testing" in cats and len(types) == 0:
        types.append("Library / General")
    if not types:
        if languages:
            types.append("CLI or General Project")
        else:
            types.append("Unknown / Empty")
    return types


def detect_project(root: Path, git: GitService | None = None, max_files: int = 20_000, persist: bool = True) -> dict:
    """Run all read-only detectors against a project directory."""
    git = git or GitService()
    tree = scan_tree(root, max_files=max_files)
    languages = detect_languages(tree)
    deps, manifest_meta, manifests_found = collect_dependencies(root, tree.manifests)
    frameworks = detect_frameworks(deps, tree)
    dep_managers = detect_dependency_managers(root, tree, languages)
    env_vars = _find_env_vars(root, tree)
    detection = {
        "languages": languages,
        "primary_language": languages[0]["name"] if languages else None,
        "frameworks": frameworks,
        "project_types": derive_project_types(languages, frameworks),
        "dependency_managers": dep_managers,
        "dependencies_count": len(deps),
        "manifests_found": manifests_found,
        "manifest_meta": manifest_meta,
        "lockfiles": tree.lockfiles,
        "git": detect_git(root, git),
        "documentation": detect_docs(tree),
        "tests": detect_tests(tree, frameworks),
        "ci": detect_ci(tree),
        "gitignore": detect_gitignore(root, tree),
        "env_files": detect_env_files(tree),
        "env_vars": env_vars,
        "tooling": detect_tooling(root, tree, manifests_found),
        "structure": {
            "top_level": tree.top_level[:50],
            "file_count": tree.file_count,
            "dir_count": tree.dir_count,
            "total_size": tree.total_size,
            "truncated": tree.truncated,
            "code_files": sum(EXTENSION_LANGUAGES.get(ext, None) is not None and c or 0 for ext, c in tree.ext_counts.items()),
        },
    }
    detection["config_issues"] = build_config_issues(detection, detection["structure"]["code_files"])
    return detection


def apply_overrides(detection: dict, overrides: dict) -> dict:
    """Apply user corrections on top of a detection snapshot (never mutates the input)."""
    if not overrides:
        return detection
    merged = json.loads(json.dumps(detection))
    primary = overrides.get("primary_language")
    if primary:
        merged["primary_language"] = primary
        languages = [l for l in merged.get("languages", []) if l["name"] != primary]
        languages.insert(0, {"name": primary, "files": 0, "confidence": 1.0, "evidence": "user override"})
        merged["languages"] = languages
    if overrides.get("frameworks") is not None:
        merged["frameworks"] = [
            {"name": name, "category": "User confirmed", "confidence": 1.0, "evidence": ["user override"]}
            for name in overrides["frameworks"] if name
        ]
    if overrides.get("dependency_managers") is not None:
        merged["dependency_managers"] = [m for m in overrides["dependency_managers"] if m]
    if overrides.get("notes"):
        merged["notes"] = overrides["notes"]
    merged["has_overrides"] = True
    return merged
