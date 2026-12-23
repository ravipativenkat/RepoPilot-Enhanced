"""Approved workspace folders. Only paths inside these folders may be touched."""

from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.paths import ensure_within_roots, normalize_dir
from app.database.models import Project, WorkspaceRoot


def list_roots(db: Session) -> list[WorkspaceRoot]:
    return list(db.execute(select(WorkspaceRoot).order_by(WorkspaceRoot.created_at)).scalars())


def root_paths(db: Session) -> list[Path]:
    return [Path(r.path) for r in list_roots(db)]


def add_root(db: Session, raw_path: str, label: str = "") -> WorkspaceRoot:
    path = normalize_dir(raw_path)
    existing = db.execute(select(WorkspaceRoot).where(WorkspaceRoot.path == str(path))).scalar_one_or_none()
    if existing:
        return existing
    root = WorkspaceRoot(path=str(path), label=label.strip()[:120])
    db.add(root)
    db.commit()
    db.refresh(root)
    return root


def resolve_inside_root(db: Session, root: WorkspaceRoot, subpath: str = "") -> Path:
    relative = (subpath or "").strip().strip("/\\")
    candidate = Path(root.path) / relative if relative else Path(root.path)
    if candidate.is_symlink():
        raise ValueError("Symlinks are not accepted as project folders.")
    resolved = candidate.resolve()
    ensure_within_roots(resolved, [Path(root.path)])
    if not resolved.is_dir():
        raise ValueError(f"Folder does not exist: {resolved}")
    return resolved


def ensure_project_allowed(db: Session, project: Project) -> Path:
    """Return the project's resolved path, enforcing the workspace allowlist."""
    roots = root_paths(db)
    if not roots:
        raise PermissionError("No workspace folders are approved yet.")
    return ensure_within_roots(Path(project.path), roots)
