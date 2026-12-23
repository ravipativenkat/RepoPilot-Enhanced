"""Shared FastAPI dependencies."""

from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.models import Project, WorkspaceRoot
from app.database.session import get_db


def get_project(project_id: int, db: Session = Depends(get_db)) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    return project


def get_root(root_id: int, db: Session = Depends(get_db)) -> WorkspaceRoot:
    root = db.get(WorkspaceRoot, root_id)
    if root is None:
        raise HTTPException(status_code=404, detail="Workspace folder not found.")
    return root
