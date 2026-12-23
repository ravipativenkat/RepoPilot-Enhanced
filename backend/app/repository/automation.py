"""Preview/apply workflow for generated repository files."""

import difflib
import hashlib
import json
import uuid
from pathlib import Path

from sqlalchemy.orm import Session

from app.database.models import OperationPlan, Project, utcnow
from app.repository.generators import (
    LICENSE_TEMPLATES,
    build_contributing,
    build_env_example,
    build_gitignore,
    build_license,
    build_readme,
)
from app.security.guidance import SECURITY_GITIGNORE_ENTRIES

KINDS = ("gitignore", "readme", "contributing", "license", "env_example", "bundle")

ENV_FILES = {".env", ".env.example", ".env.sample", ".env.template"}


class PlanError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def _hash(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _diff(path: str, existing: str | None, new: str) -> str:
    before = (existing or "").splitlines(keepends=True)
    after = new.splitlines(keepends=True)
    lines = difflib.unified_diff(before, after, fromfile=f"a/{path}" if existing is not None else "/dev/null", tofile=f"b/{path}")
    return "".join(lines)[:60_000]


def _target_files(kind: str, options: dict, detection: dict, project_path: Path) -> list[tuple[str, str]]:
    if kind == "gitignore":
        return [(".gitignore", "gitignore")]
    if kind == "readme":
        return [("README.md", "readme")]
    if kind == "contributing":
        return [("CONTRIBUTING.md", "contributing")]
    if kind == "license":
        return [("LICENSE", "license")]
    if kind == "env_example":
        return [(".env.example", "env_example")]
    if kind == "bundle":
        files = [("README.md", "readme"), (".gitignore", "gitignore")]
        if not detection.get("documentation", {}).get("contributing"):
            files.append(("CONTRIBUTING.md", "contributing"))
        if not detection.get("documentation", {}).get("license"):
            files.append(("LICENSE", "license"))
        if detection.get("env_vars") or detection.get("env_files", {}).get("present") or detection.get("env_files", {}).get("examples"):
            files.append((".env.example", "env_example"))
        return files
    raise PlanError(f"Unsupported generation kind: {kind}")


def _render(artifact: str, project: Project, options: dict, detection: dict, project_path: Path, existing: str | None) -> str:
    if artifact == "gitignore":
        content, _ = build_gitignore(detection, existing)
        return content
    if artifact == "readme":
        return build_readme(options.get("title") or project.name, options.get("description") or project.description or "", detection)
    if artifact == "contributing":
        return build_contributing(options.get("title") or project.name)
    if artifact == "license":
        return build_license(options.get("license") or "MIT", options.get("author") or "")
    if artifact == "env_example":
        content, _ = build_env_example(detection, project_path, existing)
        return content
    raise PlanError(f"Unknown artifact: {artifact}")


def create_plan(db: Session, project: Project, project_path: Path, detection: dict, kind: str, options: dict | None = None) -> OperationPlan:
    options = dict(options or {})
    if kind not in KINDS:
        raise PlanError(f"Unsupported generation kind: {kind}")
    if kind == "license" or (kind == "bundle" and options.get("include_license")):
        license_kind = options.get("license") or "MIT"
        if license_kind not in LICENSE_TEMPLATES:
            raise PlanError(f"Unsupported license type: {license_kind}. Supported: {', '.join(LICENSE_TEMPLATES)}")
    overwrite_files = set(options.get("overwrite_files") or [])
    targets = _target_files(kind, options, detection, project_path)
    entries: list[dict] = []
    for rel_path, artifact in targets:
        target = project_path / rel_path
        existing: str | None = None
        if target.exists():
            if not target.is_file() or target.is_symlink():
                raise PlanError(f"{rel_path} exists but is not a regular file.")
            existing = target.read_text(encoding="utf-8", errors="replace")
        content = _render(artifact, project, options, detection, project_path, existing)
        new_hash = _hash(content)
        if existing is None:
            action, approved, reason = "create", True, ""
        elif _hash(existing) == new_hash:
            action, approved, reason = "unchanged", False, "File already has the generated content."
        elif rel_path in overwrite_files:
            action, approved, reason = "update", True, "Overwrite approved by user."
        else:
            action, approved, reason = "update", False, "File exists. Approve overwrite to replace it, or apply to skip it."
        entries.append(
            {
                "path": rel_path,
                "artifact": artifact,
                "action": action,
                "approved": approved,
                "reason": reason,
                "content": content,
                "existing_hash": _hash(existing) if existing is not None else None,
                "new_hash": new_hash,
                "diff": _diff(rel_path, existing, content) if existing is not None and action != "unchanged" else "",
            }
        )
    plan = OperationPlan(
        id=str(uuid.uuid4()),
        project_id=project.id,
        kind=kind,
        payload_json=json.dumps({"options": options, "files": entries}),
        status="pending",
    )
    db.add(plan)
    db.commit()
    db.refresh(plan)
    return plan


def serialize_plan(plan: OperationPlan, include_content: bool = True) -> dict:
    payload = json.loads(plan.payload_json or "{}")
    files = []
    for entry in payload.get("files", []):
        item = {k: v for k, v in entry.items() if k != "content" or include_content}
        files.append(item)
    return {
        "id": plan.id,
        "project_id": plan.project_id,
        "kind": plan.kind,
        "status": plan.status,
        "created_at": plan.created_at.isoformat(),
        "applied_at": plan.applied_at.isoformat() if plan.applied_at else None,
        "options": payload.get("options", {}),
        "files": files,
    }


def apply_plan(db: Session, plan: OperationPlan, project_path: Path) -> list[dict]:
    if plan.status != "pending":
        raise PlanError(f"Plan is already {plan.status}.", status_code=409)
    payload = json.loads(plan.payload_json or "{}")
    files = payload.get("files", [])
    results: list[dict] = []
    for entry in files:
        if not entry.get("approved"):
            results.append({"path": entry["path"], "result": "skipped", "message": entry.get("reason") or "Not approved."})
            continue
        target = (project_path / entry["path"]).resolve()
        try:
            target.relative_to(project_path.resolve())
        except ValueError as exc:
            raise PlanError("Refusing to write outside the project folder.", status_code=400) from exc
        current_hash = None
        if target.exists():
            current_hash = _hash(target.read_text(encoding="utf-8", errors="replace"))
        if current_hash != entry.get("existing_hash"):
            raise PlanError(
                f"{entry['path']} changed after the preview was created. Create a new preview.", status_code=409
            )
    for entry in files:
        if not entry.get("approved"):
            continue
        target = project_path / entry["path"]
        target.parent.mkdir(parents=True, exist_ok=True)
        existed = target.exists()
        target.write_text(entry["content"], encoding="utf-8", newline="\n")
        results.append(
            {"path": entry["path"], "result": "overwritten" if existed else "created", "message": "Written."}
        )
    plan.status = "applied"
    plan.applied_at = utcnow()
    db.commit()
    return results


def build_recommendations(detection: dict) -> list[dict]:
    """Structure recommendations derived only from what was actually detected."""
    recs: list[dict] = []
    issues = {i["code"] for i in detection.get("config_issues", [])}
    if "git_not_initialized" in issues:
        recs.append({"id": "init_git", "priority": "high", "title": "Initialize Git", "detail": "Run git init and choose a default branch so changes can be tracked and protected.", "auto": "git_init"})
    if "gitignore_missing" in issues:
        recs.append({"id": "add_gitignore", "priority": "high", "title": "Add a .gitignore", "detail": "Generate ignore rules for the detected languages plus environment files, keys and editor folders.", "auto": "plan:gitignore"})
    elif "gitignore_env_uncovered" in issues:
        recs.append({"id": "secure_gitignore", "priority": "high", "title": "Ignore .env files", "detail": ".gitignore exists but does not exclude .env files. Apply the .gitignore plan to append the missing entries.", "auto": "plan:gitignore"})
    if "readme_missing" in issues:
        recs.append({"id": "add_readme", "priority": "high", "title": "Add a README", "detail": "Generate a README from the detected stack, structure and run commands.", "auto": "plan:readme"})
    if "env_file_present" in issues or "env_file_tracked" in issues:
        recs.append({"id": "env_example", "priority": "medium", "title": "Create .env.example", "detail": "Document required variable names with empty values so teammates know what to configure.", "auto": "plan:env_example"})
    if "tests_missing" in issues:
        recs.append({"id": "add_tests", "priority": "medium", "title": "Add a tests/ folder", "detail": "No tests were detected. Create a tests/ directory with at least one test for the main behaviour.", "auto": None})
    if "manifest_missing" in issues:
        recs.append({"id": "add_manifest", "priority": "medium", "title": "Add a dependency manifest", "detail": "No package manifest was found. Add pyproject.toml / requirements.txt / package.json so dependencies are reproducible.", "auto": None})
    if "license_missing" in issues:
        recs.append({"id": "add_license", "priority": "low", "title": "Choose a license", "detail": "Generate a LICENSE file (MIT, BSD-3-Clause, ISC or Unlicense).", "auto": "plan:license"})
    if "ci_missing" in issues:
        recs.append({"id": "add_ci", "priority": "low", "title": "Add a CI workflow", "detail": "No CI configuration was found. A GitHub Actions workflow can run tests on every push.", "auto": None})
    if not detection.get("documentation", {}).get("docs_dir") and detection.get("structure", {}).get("file_count", 0) > 8:
        recs.append({"id": "docs_dir", "priority": "low", "title": "Add a docs/ folder", "detail": "The project has several files but no docs folder. Consider documenting setup and architecture there.", "auto": None})
    return recs


def security_gitignore_entries() -> list[str]:
    return list(SECURITY_GITIGNORE_ENTRIES)
