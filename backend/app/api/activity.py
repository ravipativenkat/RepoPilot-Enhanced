"""Dashboard and Activity Log endpoints."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import TeamMember, WorkTask
from app.database.session import get_db
from app.detectors.engine import apply_overrides
from app.security import service as security_service
from app.services import audit
from app.services.projects import attention_reasons, list_projects, load_detection, load_overrides

router = APIRouter(tags=["activity"])


@router.get("/activity")
def activity(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    project_id: int | None = None,
    action: str | None = None,
    status: str | None = None,
    db: Session = Depends(get_db),
) -> dict:
    entries, total = audit.list_entries(
        db, page=page, page_size=page_size, project_id=project_id, action=action or None, status=status or None
    )
    return {"entries": [audit.serialize(e) for e in entries], "total": total, "page": page, "page_size": page_size}


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db)) -> dict:
    projects = list_projects(db)
    attention: list[dict] = []
    severity_totals = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    scores: list[int] = []
    scanned = 0
    for project in projects:
        detection = load_detection(project)
        merged = apply_overrides(detection, load_overrides(project)) if detection else {}
        sec = security_service.security_summary(db, project.id)
        if sec["status"] != "not_scanned":
            scanned += 1
            for key in severity_totals:
                severity_totals[key] += sec["severity_counts"][key]
        reasons = attention_reasons(merged, project.readiness_score) if detection else ["Project has not been scanned yet."]
        if sec["status"] == "action_required":
            reasons = [f"Security scan found {sec['findings_count']} potential secret(s)."] + reasons
        if reasons:
            attention.append({
                "project_id": project.id,
                "name": project.name,
                "readiness_score": project.readiness_score,
                "reasons": reasons[:3],
                "security_status": sec["status"],
            })
        if project.readiness_score is not None:
            scores.append(project.readiness_score)
    recent, _ = audit.list_entries(db, page=1, page_size=8)
    open_tasks = db.execute(select(func.count(WorkTask.id)).where(WorkTask.status != "done")).scalar_one()
    team_members = db.execute(select(func.count(TeamMember.id))).scalar_one()
    return {
        "total_projects": len(projects),
        "connected_repositories": sum(1 for p in projects if p.github_full_name),
        "projects_requiring_attention": len(attention),
        "attention_projects": attention[:6],
        "security_warnings": severity_totals,
        "projects_scanned": scanned,
        "average_readiness": round(sum(scores) / len(scores)) if scores else None,
        "open_tasks": open_tasks,
        "pending_pull_requests": 0,
        "team_members": team_members,
        "recent_operations": [audit.serialize(e) for e in recent],
    }
