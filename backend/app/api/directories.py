"""Workspace folder allowlist endpoints."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Project, WorkspaceRoot
from app.database.session import get_db
from app.schemas import RootCreate
from app.services import audit
from app.services.folder_picker import pick_folder
from app.services.roots import add_root, list_roots

router = APIRouter(prefix="/directories", tags=["directories"])


def _serialize(root: WorkspaceRoot) -> dict:
    return {"id": root.id, "path": root.path, "label": root.label, "created_at": root.created_at.isoformat()}


@router.get("")
def get_directories(db: Session = Depends(get_db)) -> dict:
    return {"directories": [_serialize(r) for r in list_roots(db)]}


@router.post("")
def create_directory(payload: RootCreate, db: Session = Depends(get_db)) -> dict:
    try:
        root = add_root(db, payload.path, payload.label)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    audit.record(db, "directory.add", f"Approved workspace folder {root.path}", details={"root_id": root.id})
    return _serialize(root)


@router.post("/pick")
def pick_directory(db: Session = Depends(get_db)) -> dict:
    """Open the operating system's native folder dialog on the local machine."""
    result = pick_folder()
    if not result["picked"]:
        return {"picked": False, "available": result["available"], "message": result["message"], "directory": None}
    try:
        root = add_root(db, result["path"], "")
    except ValueError as exc:
        return {"picked": False, "available": True, "message": str(exc), "directory": None}
    audit.record(db, "directory.add", f"Approved workspace folder {root.path}", details={"root_id": root.id, "via": "folder picker"})
    return {"picked": True, "available": True, "message": "Folder added.", "directory": _serialize(root)}


@router.delete("/{root_id}")
def delete_directory(root_id: int, db: Session = Depends(get_db)) -> dict:
    root = db.get(WorkspaceRoot, root_id)
    if root is None:
        raise HTTPException(status_code=404, detail="Workspace folder not found.")
    attached = db.execute(select(Project).where(Project.root_id == root_id)).scalars().first()
    if attached is not None:
        raise HTTPException(status_code=409, detail="Remove the projects in this folder from RepoPilot first.")
    path = root.path
    db.delete(root)
    db.commit()
    audit.record(db, "directory.remove", f"Removed workspace folder {path} (files were not touched)")
    return {"removed": True}
