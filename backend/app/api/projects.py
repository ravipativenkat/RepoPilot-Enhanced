"""Project registration and detection endpoints."""

import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.completeness.checks import evaluate
from app.database.models import AuditLog, OperationPlan, Project, SecurityFinding, SecurityScan, WorkspaceRoot
from app.database.session import get_db
from app.repository.automation import build_recommendations
from app.schemas import NewFolderCreate, Overrides, ProjectCreate, ProjectUpdate
from app.services import audit
from app.services.projects import (
    get_git,
    list_projects,
    load_detection,
    load_overrides,
    refresh_detection,
    serialize_project,
    touch,
)
from app.services.roots import ensure_project_allowed, resolve_inside_root

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("")
def get_projects(search: str = "", db: Session = Depends(get_db)) -> dict:
    projects = list_projects(db)
    needle = search.strip().lower()
    items = [serialize_project(db, p) for p in projects]
    if needle:
        items = [p for p in items if needle in p["name"].lower() or needle in p["path"].lower()
                 or needle in (p["primary_language"] or "").lower()]
    return {"projects": items, "total": len(items)}


@router.post("", status_code=201)
def register_project(payload: ProjectCreate, db: Session = Depends(get_db)) -> dict:
    root = db.get(WorkspaceRoot, payload.root_id)
    if root is None:
        raise HTTPException(status_code=404, detail="Workspace folder not found. Add it first.")
    try:
        path = resolve_inside_root(db, root, payload.subpath)
    except (ValueError, PermissionError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    existing = db.execute(select(Project).where(Project.path == str(path))).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=409, detail="This folder is already registered as a project.")
    name = (payload.name or path.name or str(path)).strip()[:200]
    project = Project(name=name, path=str(path), root_id=root.id, description=payload.description.strip())
    db.add(project)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="This folder is already registered as a project.") from exc
    db.refresh(project)
    detection = refresh_detection(db, project)
    audit.record(
        db, "project.register", f"Registered project '{project.name}' at {project.path}",
        project_id=project.id,
        details={"primary_language": detection.get("primary_language"),
                 "frameworks": [f["name"] for f in detection.get("frameworks", [])]},
    )
    return serialize_project(db, project, detailed=True)


@router.post("/new-folder", status_code=201)
def create_project_folder(payload: NewFolderCreate, db: Session = Depends(get_db)) -> dict:
    root = db.get(WorkspaceRoot, payload.root_id)
    if root is None:
        raise HTTPException(status_code=404, detail="Workspace folder not found. Add it first.")
    folder = (Path(root.path) / payload.folder_name).resolve()
    try:
        folder.relative_to(Path(root.path).resolve())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Folder must stay inside the workspace folder.") from exc
    if folder.exists():
        raise HTTPException(status_code=409, detail="A folder with this name already exists. Register it as a project instead.")
    folder.mkdir(parents=True)
    project = Project(name=(payload.name or payload.folder_name).strip()[:200], path=str(folder),
                      root_id=root.id, description=payload.description.strip())
    db.add(project)
    db.commit()
    db.refresh(project)
    refresh_detection(db, project)
    audit.record(db, "project.create_folder", f"Created project folder {folder}", project_id=project.id)
    return serialize_project(db, project, detailed=True)


@router.get("/{project_id}")
def get_project_detail(project_id: int, db: Session = Depends(get_db)) -> dict:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    return serialize_project(db, project, detailed=True)


@router.patch("/{project_id}")
def update_project(project_id: int, payload: ProjectUpdate, db: Session = Depends(get_db)) -> dict:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    changes: dict = {}
    if payload.name is not None:
        project.name = payload.name.strip()
        changes["name"] = project.name
    if payload.description is not None:
        project.description = payload.description.strip()
        changes["description"] = project.description
    if payload.overrides is not None:
        overrides: dict = payload.overrides.model_dump(exclude_none=True)
        overrides = _clean_overrides(overrides)
        project.overrides_json = json.dumps(overrides)
        changes["overrides"] = overrides
    touch(project)
    db.commit()
    audit.record(db, "project.update", f"Updated project '{project.name}'", project_id=project.id, details=changes)
    return serialize_project(db, project, detailed=True)


def _clean_overrides(overrides: dict) -> dict:
    cleaned: dict = {}
    if overrides.get("primary_language"):
        cleaned["primary_language"] = str(overrides["primary_language"]).strip()[:60]
    if overrides.get("frameworks") is not None:
        seen, frameworks = set(), []
        for name in overrides["frameworks"]:
            name = str(name).strip()[:60]
            if name and name.lower() not in seen:
                seen.add(name.lower())
                frameworks.append(name)
        cleaned["frameworks"] = frameworks[:50]
    if overrides.get("dependency_managers") is not None:
        cleaned["dependency_managers"] = [str(m).strip()[:60] for m in overrides["dependency_managers"] if str(m).strip()][:20]
    if overrides.get("notes"):
        cleaned["notes"] = str(overrides["notes"]).strip()[:1000]
    return cleaned


@router.post("/{project_id}/rescan")
def rescan_project(project_id: int, db: Session = Depends(get_db)) -> dict:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    detection = refresh_detection(db, project)
    audit.record(db, "project.rescan", f"Re-scanned '{project.name}'",
                 project_id=project.id,
                 details={"primary_language": detection.get("primary_language"),
                          "readiness_score": project.readiness_score})
    return serialize_project(db, project, detailed=True)


@router.delete("/{project_id}")
def remove_project(project_id: int, db: Session = Depends(get_db)) -> dict:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    name, path = project.name, project.path
    db.execute(update(AuditLog).where(AuditLog.project_id == project_id).values(project_id=None))
    db.execute(delete(OperationPlan).where(OperationPlan.project_id == project_id))
    db.execute(delete(SecurityFinding).where(SecurityFinding.project_id == project_id))
    db.execute(delete(SecurityScan).where(SecurityScan.project_id == project_id))
    db.delete(project)
    db.commit()
    audit.record(db, "project.remove", f"Removed project '{name}' from RepoPilot (files on disk were not changed)",
                 details={"path": path})
    # the audit entry written above intentionally has no project_id (the project no longer exists)
    return {"removed": True, "files_deleted": False}


@router.get("/{project_id}/recommendations")
def project_recommendations(project_id: int, db: Session = Depends(get_db)) -> dict:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    detection = load_detection(project)
    return {
        "project_id": project.id,
        "recommendations": build_recommendations(detection) if detection else [],
        "completeness": evaluate(detection) if detection else None,
    }


@router.get("/{project_id}/completeness")
def project_completeness(project_id: int, db: Session = Depends(get_db)) -> dict:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    detection = refresh_detection(db, project)
    return {"project_id": project.id, "completeness": evaluate(detection),
            "overrides": load_overrides(project)}
