"""System, settings, logs, backup and export endpoints."""

import json
import shutil
import sqlite3
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import __version__
from app.core.config import get_settings
from app.core.redaction import redact_text
from app.database.models import AuditLog, Project, SecurityScan, WorkspaceRoot
from app.database.session import get_db, get_profile_database_path
from app.repository.git import GitService
from app.schemas import SettingsUpdate
from app.security.scanner import GitleaksScanner
from app.services import audit, settings_store
from app.services.projects import load_detection, load_overrides, serialize_project

router = APIRouter(tags=["system"])


@router.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "repopilot", "version": __version__}


@router.get("/system/tools")
def tools(db: Session = Depends(get_db)) -> dict:
    executable = settings_store.get_setting(db, "git_executable") or "git"
    git = GitService(executable)
    gh = shutil.which("gh")
    ruff = shutil.which("ruff")
    eslint = shutil.which("eslint")
    gitleaks = GitleaksScanner()
    return {
        "git": {"installed": git.is_available(), "version": git.version(), "executable": executable},
        "gh": {"installed": bool(gh)},
        "gitleaks": {"installed": gitleaks.available(), "version": gitleaks.version()},
        "ruff": {"installed": bool(ruff)},
        "eslint": {"installed": bool(eslint)},
    }


@router.get("/settings")
def get_settings_view(db: Session = Depends(get_db)) -> dict:
    settings = get_settings()
    return {
        "values": settings_store.all_settings(db),
        "operating_modes": list(settings_store.OPERATING_MODES),
        "allowed_origins": settings.allowed_origin_list,
        "api_token_required": bool(settings.api_token),
        "data_dir": str(get_profile_database_path().parent),
    }


@router.put("/settings")
def update_settings(payload: SettingsUpdate, db: Session = Depends(get_db)) -> dict:
    updated = {}
    updates = payload.model_dump(exclude_none=True)
    if "default_branch" in updates:
        branch = updates["default_branch"].strip()
        if not branch or ".." in branch or any(ch in branch for ch in " ~^:?*[\\") or branch.startswith(("-", "/", ".")):
            raise HTTPException(status_code=400, detail="Invalid default branch name.")
        updates["default_branch"] = branch
    if "git_executable" in updates:
        updates["git_executable"] = updates["git_executable"].strip() or "git"
    for key, value in updates.items():
        settings_store.set_setting(db, key, value)
        updated[key] = value
    audit.record(db, "settings.update", f"Updated settings: {', '.join(sorted(updated)) or 'none'}", details=updated)
    return {"values": settings_store.all_settings(db), "updated": sorted(updated)}


@router.get("/system/logs")
def logs(lines: int = 200, _db: Session = Depends(get_db)) -> dict:
    lines = max(1, min(lines, 1000))
    entries = list(_db.execute(select(AuditLog).order_by(AuditLog.id.desc()).limit(lines)).scalars())
    content = [
        f"{entry.timestamp.isoformat()} {entry.status.upper()} {entry.action} {entry.summary}"
        for entry in reversed(entries)
    ]
    return {"file": "profile activity", "lines": [redact_text(line) for line in content]}


@router.post("/system/backup")
def create_backup(db: Session = Depends(get_db)) -> dict:
    settings = get_settings()
    profile_db_path = get_profile_database_path()
    backups_dir = profile_db_path.parent / "backups"
    backups_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    target = backups_dir / f"repopilot-{stamp}.db"
    db_path = profile_db_path
    if not db_path.is_file():
        raise HTTPException(status_code=404, detail="Database file not found.")
    source = sqlite3.connect(str(db_path))
    destination = sqlite3.connect(str(target))
    try:
        source.backup(destination)
    finally:
        destination.close()
        source.close()
    audit.record(db, "system.backup", f"Created database backup {target.name}", details={"file": target.name})
    return {"file": target.name, "size_bytes": target.stat().st_size}


@router.get("/system/backups")
def list_backups(_db: Session = Depends(get_db)) -> dict:
    backups_dir = get_profile_database_path().parent / "backups"
    if not backups_dir.is_dir():
        return {"backups": []}
    items = []
    for path in sorted(backups_dir.glob("repopilot-*.db"), reverse=True)[:50]:
        items.append({"file": path.name, "size_bytes": path.stat().st_size,
                      "modified_at": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()})
    return {"backups": items}


@router.get("/system/export")
def export_data(db: Session = Depends(get_db)) -> dict:
    roots = list(db.execute(select(WorkspaceRoot).order_by(WorkspaceRoot.id)).scalars())
    projects = list(db.execute(select(Project).order_by(Project.id)).scalars())
    audits = list(db.execute(select(AuditLog).order_by(AuditLog.id.desc()).limit(5000)).scalars())
    scans = list(db.execute(select(SecurityScan).order_by(SecurityScan.id.desc()).limit(1000)).scalars())
    return {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "version": __version__,
        "settings": settings_store.all_settings(db),
        "workspace_roots": [{"path": r.path, "label": r.label, "created_at": r.created_at.isoformat()} for r in roots],
        "projects": [
            {**serialize_project(db, p), "overrides": load_overrides(p),
             "detected_keys": sorted(load_detection(p).keys())}
            for p in projects
        ],
        "security_scans": [
            {"id": s.id, "project_id": s.project_id, "scope": s.scope, "tool": s.tool,
             "finished_at": s.finished_at.isoformat() if s.finished_at else None,
             "files_scanned": s.files_scanned, "findings_count": s.findings_count}
            for s in scans
        ],
        "audit_logs": [audit.serialize(a) for a in audits],
    }
