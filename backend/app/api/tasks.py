"""Local Kanban task endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.database.models import Project, TeamMember, WorkTask
from app.database.session import get_db
from app.schemas import TaskCreate, TaskUpdate
from app.services import audit

router = APIRouter(prefix="/tasks", tags=["tasks"])


def _serialize(task: WorkTask) -> dict:
    return {
        "id": task.id,
        "title": task.title,
        "description": task.description,
        "status": task.status,
        "priority": task.priority,
        "project_id": task.project_id,
        "project_name": task.project.name if task.project else None,
        "assignee_id": task.assignee_id,
        "assignee_name": task.assignee.display_name if task.assignee else None,
        "assignee_github_username": task.assignee.github_username if task.assignee else None,
        "branch_name": task.branch_name,
        "pull_request_url": task.pull_request_url,
        "commit_sha": task.commit_sha,
        "due_date": task.due_date,
        "created_at": task.created_at.isoformat(),
        "updated_at": task.updated_at.isoformat(),
    }


def _validate_links(db: Session, project_id: int | None, assignee_id: int | None) -> None:
    if project_id is not None and db.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    if assignee_id is not None and db.get(TeamMember, assignee_id) is None:
        raise HTTPException(status_code=404, detail="Team member not found.")


@router.get("")
def list_tasks(
    project_id: int | None = None,
    status: str | None = None,
    search: str = Query(default="", max_length=120),
    db: Session = Depends(get_db),
) -> dict:
    query = select(WorkTask).options(joinedload(WorkTask.project), joinedload(WorkTask.assignee))
    if project_id is not None:
        query = query.where(WorkTask.project_id == project_id)
    if status:
        query = query.where(WorkTask.status == status)
    needle = search.strip().lower()
    if needle:
        query = query.where(WorkTask.title.ilike(f"%{needle}%"))
    tasks = db.execute(query.order_by(WorkTask.updated_at.desc(), WorkTask.id.desc())).scalars().all()
    return {"tasks": [_serialize(task) for task in tasks], "total": len(tasks)}


@router.post("", status_code=201)
def create_task(payload: TaskCreate, db: Session = Depends(get_db)) -> dict:
    _validate_links(db, payload.project_id, payload.assignee_id)
    values = payload.model_dump()
    values["title"] = payload.title.strip()
    values["description"] = payload.description.strip()
    task = WorkTask(**values)
    db.add(task)
    db.commit()
    db.refresh(task)
    audit.record(db, "task.create", f"Created task '{task.title}'", project_id=task.project_id, details={"task_id": task.id, "status": task.status, "priority": task.priority})
    return _serialize(task)


@router.patch("/{task_id}")
def update_task(task_id: int, payload: TaskUpdate, db: Session = Depends(get_db)) -> dict:
    task = db.execute(select(WorkTask).options(joinedload(WorkTask.project), joinedload(WorkTask.assignee)).where(WorkTask.id == task_id)).scalar_one_or_none()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found.")
    changes = payload.model_dump(exclude_unset=True)
    _validate_links(db, changes.get("project_id", task.project_id), changes.get("assignee_id", task.assignee_id))
    old_project_id = task.project_id
    if "title" in changes and changes["title"] is not None:
        changes["title"] = changes["title"].strip()
    if "description" in changes and changes["description"] is not None:
        changes["description"] = changes["description"].strip()
    for key, value in changes.items():
        setattr(task, key, value)
    db.commit()
    db.refresh(task)
    audit.record(db, "task.update", f"Updated task '{task.title}'", project_id=task.project_id or old_project_id, details={"task_id": task.id, "fields": sorted(changes)})
    return _serialize(task)


@router.delete("/{task_id}")
def delete_task(task_id: int, db: Session = Depends(get_db)) -> dict:
    task = db.get(WorkTask, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found.")
    title, project_id = task.title, task.project_id
    db.delete(task)
    db.commit()
    audit.record(db, "task.delete", f"Deleted task '{title}'", project_id=project_id)
    return {"deleted": True}
