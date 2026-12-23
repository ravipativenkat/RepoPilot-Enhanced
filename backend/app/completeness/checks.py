"""Transparent repository completeness score computed only from real checks."""

from pathlib import Path

CATEGORY_WEIGHTS = {"required": 3, "recommended": 2, "optional": 1}
CATEGORY_LABELS = {"required": "Required", "recommended": "Recommended", "optional": "Optional", "not_applicable": "Not applicable"}


def _item(
    item_id: str,
    title: str,
    category: str,
    present: bool,
    why: str,
    *,
    auto_fix: str | None = None,
    detail: str | None = None,
) -> dict:
    weight = CATEGORY_WEIGHTS.get(category, 0)
    return {
        "id": item_id,
        "title": title,
        "category": category,
        "present": bool(present),
        "weight": weight,
        "earned": weight if present and category != "not_applicable" else 0,
        "why": why,
        "detail": detail,
        "auto_fix": auto_fix,
    }


def grade_for(score: int) -> str:
    if score >= 90:
        return "Excellent"
    if score >= 75:
        return "Good"
    if score >= 60:
        return "Fair"
    return "Needs attention"


def evaluate(detection: dict) -> dict:
    if not detection:
        return {"score": 0, "grade": "Not scanned", "items": [], "counts": {}, "earned": 0, "possible": 0}
    git = detection.get("git", {})
    docs = detection.get("documentation", {})
    tests = detection.get("tests", {})
    ignore = detection.get("gitignore", {})
    env = detection.get("env_files", {})
    ci = detection.get("ci", {})
    tooling = detection.get("tooling", {})
    structure = detection.get("structure", {})
    lang_names = {l["name"] for l in detection.get("languages", [])}
    framework_names = {f["name"] for f in detection.get("frameworks", [])}
    configs = set(tooling.get("config_files", []))
    env_vars = detection.get("env_vars") or []
    has_env_need = bool(env_vars or env.get("present") or env.get("examples"))
    tracked_env = env.get("tracked") or []
    env_files_present = env.get("present") or []

    items: list[dict] = []

    items.append(_item("git_repo", "Git repository initialized", "required", git.get("is_repo", False),
                       "Version control protects every change and is required before publishing.", auto_fix="git_init"))
    items.append(_item("readme", "README file", "required", bool(docs.get("readme")),
                       "Explains what the project does and how to run it.", auto_fix="plan:readme",
                       detail=docs.get("readme")))
    items.append(_item("gitignore", ".gitignore file", "required", bool(ignore.get("present")),
                       "Keeps build output, dependencies and secret files out of Git.", auto_fix="plan:gitignore"))
    if env_files_present:
        protected = bool(ignore.get("covers_env")) and not tracked_env
        items.append(_item("env_protected", "Secret (.env) files protected", "required", protected,
                           ".env files must be ignored by Git and never tracked.",
                           auto_fix=None if tracked_env else "plan:gitignore",
                           detail=f"Tracked: {', '.join(tracked_env)}" if tracked_env else None))
    else:
        items.append(_item("env_protected", "Secret (.env) files protected", "not_applicable", True,
                           "No .env files were found in the project."))

    if structure.get("code_files", 0) > 0 or detection.get("manifests_found"):
        items.append(_item("manifest", "Dependency manifest", "required", bool(detection.get("manifests_found")),
                           "A manifest makes dependencies reproducible and enables dependency security checks.",
                           detail=", ".join(detection.get("manifests_found", [])) or None))
    else:
        items.append(_item("manifest", "Dependency manifest", "not_applicable", True, "No source code detected yet."))

    if git.get("is_repo"):
        items.append(_item("git_user", "Git user.name and user.email configured", "recommended", git.get("user_configured", False),
                           "Commits need an author identity; configure it locally for this repository."))
        items.append(_item("initial_commit", "At least one commit", "recommended", git.get("has_commits", False),
                           "The first commit creates a recoverable baseline."))
    else:
        items.append(_item("git_user", "Git user.name and user.email configured", "not_applicable", True, "Not a Git repository yet."))
        items.append(_item("initial_commit", "At least one commit", "not_applicable", True, "Not a Git repository yet."))

    items.append(_item("tests", "Automated tests", "recommended", tests.get("has_tests", False),
                       "Tests catch regressions before code reaches other people.",
                       detail=(f"{tests.get('test_files', 0)} test file(s)" if tests.get("has_tests") else None)))

    lockfiles = detection.get("lockfiles") or []
    managers = detection.get("dependency_managers") or []
    if managers:
        items.append(_item("lockfile", "Dependency lockfile", "recommended", bool(lockfiles),
                           "A lockfile pins exact dependency versions for reproducible installs.",
                           detail=", ".join(Path(l).name for l in lockfiles) or None))
    else:
        items.append(_item("lockfile", "Dependency lockfile", "not_applicable", True, "No dependency manager detected."))

    items.append(_item("license", "LICENSE file", "recommended", bool(docs.get("license")),
                       "Tells others what they may legally do with the code.", auto_fix="plan:license"))
    items.append(_item("ci", "Continuous integration workflow", "optional", any(ci.values()),
                       "Runs checks automatically on every push.",
                       detail=", ".join(k for k, v in ci.items() if v) or None))

    if has_env_need:
        items.append(_item("env_example", ".env.example documents variables", "recommended", bool(env.get("examples")),
                           "Documents required variable names without exposing values.", auto_fix="plan:env_example",
                           detail=f"{len(env_vars)} variable(s) referenced in code" if env_vars else None))
    else:
        items.append(_item("env_example", ".env.example documents variables", "not_applicable", True,
                           "No environment variables referenced in the code."))

    lint_applicable = bool(lang_names & {"Python", "JavaScript", "TypeScript"})
    if lint_applicable:
        lint_present = bool(
            framework_names & {"Ruff", "ESLint"}
            or configs & {"ruff.toml", ".ruff.toml", ".flake8", ".eslintrc", ".eslintrc.js", ".eslintrc.json", ".eslintrc.cjs", "eslint.config.js", "eslint.config.mjs", "biome.json"}
            or ".pre-commit-config.yaml" in configs
        )
        items.append(_item("linter", "Linter configuration", "recommended", lint_present,
                           "A linter catches common mistakes before review."))
        fmt_present = bool(
            "Prettier" in framework_names
            or configs & {".prettierrc", ".prettierrc.json", "prettier.config.js", ".editorconfig"}
            or "ruff.toml" in configs or ".ruff.toml" in configs
        )
        items.append(_item("formatter", "Formatter configuration", "optional", fmt_present,
                           "Consistent formatting keeps diffs small and readable."))
    else:
        items.append(_item("linter", "Linter configuration", "not_applicable", True, "No Python or JavaScript code detected."))
        items.append(_item("formatter", "Formatter configuration", "not_applicable", True, "No Python or JavaScript code detected."))

    items.append(_item("contributing", "CONTRIBUTING guide", "optional", bool(docs.get("contributing")),
                       "Explains how others can contribute.", auto_fix="plan:contributing"))
    items.append(_item("docs", "docs/ folder", "optional", bool(docs.get("docs_dir")),
                       "Holds longer documentation separate from the README."))
    items.append(_item("security_policy", "SECURITY.md policy", "optional", bool(docs.get("security_policy")),
                       "Explains how to report vulnerabilities privately."))
    items.append(_item("changelog", "CHANGELOG", "optional", bool(docs.get("changelog")),
                       "Records notable changes between releases."))

    applicable = [i for i in items if i["category"] != "not_applicable"]
    earned = sum(i["earned"] for i in applicable)
    possible = sum(i["weight"] for i in applicable)
    score = round(100 * earned / possible) if possible else 0
    counts = {
        "present": sum(1 for i in applicable if i["present"]),
        "applicable": len(applicable),
        "missing_required": sum(1 for i in applicable if not i["present"] and i["category"] == "required"),
        "missing_recommended": sum(1 for i in applicable if not i["present"] and i["category"] == "recommended"),
        "missing_optional": sum(1 for i in applicable if not i["present"] and i["category"] == "optional"),
    }
    return {
        "score": score,
        "grade": grade_for(score),
        "earned": earned,
        "possible": possible,
        "items": items,
        "counts": counts,
        "categories": CATEGORY_LABELS,
    }
