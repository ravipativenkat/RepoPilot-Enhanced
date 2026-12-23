"""Contributor branch inventory and read-only integration preview endpoints."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.redaction import redact_text
from app.database.models import Project
from app.database.session import get_db
from app.repository.git import GitError
from app.schemas import IntegrationReviewRequest
from app.services.integration import local_branches, review_integration
from app.services.projects import get_git
from app.services.roots import ensure_project_allowed

router = APIRouter(tags=["integration"])


def _project(db: Session, project_id: int) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    return project


@router.get("/projects/{project_id}/integration/branches")
def integration_branches(project_id: int, db: Session = Depends(get_db)) -> dict:
    project = _project(db, project_id)
    path = ensure_project_allowed(db, project)
    return local_branches(path, get_git(db))


@router.post("/projects/{project_id}/integration/review")
def integration_review(project_id: int, payload: IntegrationReviewRequest, db: Session = Depends(get_db)) -> dict:
    project = _project(db, project_id)
    path = ensure_project_allowed(db, project)
    try:
        return review_integration(path, get_git(db), payload.base_branch.strip(), payload.contributor_branch.strip())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except GitError as exc:
        raise HTTPException(status_code=502, detail=redact_text(str(exc))) from exc
