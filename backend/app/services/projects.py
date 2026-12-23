"""Project registration, detection refresh and serialization."""

import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.completeness.checks import evaluate
from app.core.config import get_settings
from app.database.models import Project, utcnow
from app.detectors.engine import apply_overrides, build_config_issues, detect_project
from app.repository.git import GitService
from app.security import service as security_service
from app.services import settings_store
from app.services.roots import ensure_project_allowed


def get_git(db: Session) -> GitService:
    return GitService(settings_store.get_setting(db, "git_executable") or "git")


def load_detection(project: Project) -> dict:
    return json.loads(project.detected_json or "{}")


def load_overrides(project: Project) -> dict:
    return json.loads(project.overrides_json or "{}")


def refresh_detection(db: Session, project: Project, git: GitService | None = None) -> dict:
    """Re-run read-only detection and persist the snapshot plus readiness score."""
    git = git or get_git(db)
    path = ensure_project_allowed(db, project)
    detection = detect_project(path, git=git, max_files=get_settings().max_scan_files)
    tracked: set[str] = set()
    if detection["git"]["is_repo"]:
        tracked = set(git.tracked_files(path))
    detection["env_files"]["tracked"] = [f for f in detection["env_files"]["present"] if f in tracked]
    detection["config_issues"] = build_config_issues(detection, detection["structure"]["code_files"])
    completeness = evaluate(detection)
    project.detected_json = json.dumps(detection, default=str)
    project.readiness_score = completeness["score"]
    project.is_git_repo = detection["git"]["is_repo"]
    if detection["git"].get("branch"):
        project.default_branch = detection["git"]["branch"]
    db.commit()
    db.refresh(project)
    return detection


def attention_reasons(detection: dict, score: int | None) -> list[str]:
    reasons = [
        issue["message"]
        for issue in detection.get("config_issues", [])
        if issue.get("severity") in ("critical", "warning")
    ]
    if score is not None and score < 60:
        reasons.append(f"Readiness score is low ({score}%).")
    return reasons


def serialize_project(db: Session, project: Project, detailed: bool = False) -> dict:
    detection = load_detection(project)
    overrides = load_overrides(project)
    merged = apply_overrides(detection, overrides) if detection else {}
    completeness = evaluate(detection) if detection else {"score": 0, "grade": "Not scanned", "items": [], "counts": {}}
    reasons = attention_reasons(merged, project.readiness_score) if detection else []
    data = {
        "id": project.id,
        "name": project.name,
        "path": project.path,
        "description": project.description,
        "primary_language": merged.get("primary_language"),
        "languages": [l["name"] for l in merged.get("languages", [])],
        "frameworks": [f["name"] for f in merged.get("frameworks", [])],
        "project_types": merged.get("project_types", []),
        "dependency_managers": merged.get("dependency_managers", []),
        "readiness_score": project.readiness_score,
        "readiness_grade": completeness.get("grade"),
        "is_git_repo": project.is_git_repo,
        "default_branch": project.default_branch,
        "github_full_name": project.github_full_name,
        "github_html_url": project.github_html_url,
        "github_visibility": project.github_visibility,
        "issues_count": len(merged.get("config_issues", [])),
        "attention_reasons": reasons,
        "needs_attention": bool(reasons),
        "created_at": project.created_at.isoformat() if project.created_at else None,
        "updated_at": project.updated_at.isoformat() if project.updated_at else None,
        "last_scanned_at": project.last_scanned_at.isoformat() if project.last_scanned_at else None,
    }
    if detailed:
        data["detection"] = merged
        data["overrides"] = overrides
        data["completeness"] = completeness
        data["security"] = security_service.security_summary(db, project.id)
    return data


def list_projects(db: Session) -> list[Project]:
    return list(db.execute(select(Project).order_by(Project.updated_at.desc(), Project.id.desc())).scalars())


def touch(project: Project) -> None:
    project.updated_at = utcnow()
