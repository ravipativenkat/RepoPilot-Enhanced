"""Snapshot reports for repository readiness, security, work and activity."""

import csv
import io
import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import AuditLog, Project, ReportSnapshot, SecurityFinding, SecurityScan, WorkTask
from app.database.session import get_db
from app.security.service import security_summary
from app.schemas import ReportSnapshotCreate
from app.services import audit
from app.services.projects import list_projects

router = APIRouter(prefix="/reports", tags=["reports"])


def build_report(db: Session, days: int, project_id: int | None = None) -> dict:
    projects = list_projects(db)
    if project_id is not None:
        projects = [project for project in projects if project.id == project_id]
    since = datetime.now(timezone.utc) - timedelta(days=days)
    rows = []
    for project in projects:
        security = security_summary(db, project.id)
        open_tasks = db.execute(
            select(func.count(WorkTask.id)).where(WorkTask.project_id == project.id, WorkTask.status != "done")
        ).scalar_one()
        rows.append({
            "project_id": project.id,
            "project": project.name,
            "path": project.path,
            "readiness": project.readiness_score,
            "github_repository": project.github_full_name,
            "security_status": security["status"],
            "security_findings": security["findings_count"],
            "open_tasks": open_tasks,
            "last_scanned_at": project.last_scanned_at.isoformat() if project.last_scanned_at else None,
        })
    status_counts = {
        status: db.execute(select(func.count(WorkTask.id)).where(WorkTask.status == status, *([WorkTask.project_id == project_id] if project_id is not None else []))).scalar_one()
        for status in ("backlog", "todo", "in_progress", "review", "done")
    }
    severity_counts = {
        severity: db.execute(
            select(func.count(SecurityFinding.id)).join(SecurityScan, SecurityFinding.scan_id == SecurityScan.id)
            .where(SecurityFinding.severity == severity, SecurityScan.finished_at >= since,
                   *([SecurityFinding.project_id == project_id] if project_id is not None else []))
        ).scalar_one()
        for severity in ("critical", "high", "medium", "low")
    }
    recent_activity = db.execute(
        select(AuditLog).where(AuditLog.timestamp >= since, *([AuditLog.project_id == project_id] if project_id is not None else []))
        .order_by(AuditLog.timestamp.desc()).limit(30)
    ).scalars().all()
    readiness = [row["readiness"] for row in rows if row["readiness"] is not None]
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "period_days": days,
        "project_filter": project_id,
        "summary": {
            "projects": len(rows),
            "average_readiness": round(sum(readiness) / len(readiness)) if readiness else None,
            "connected_repositories": sum(bool(row["github_repository"]) for row in rows),
            "open_tasks": sum(count for status, count in status_counts.items() if status != "done"),
            "activity_events": len(recent_activity),
            "security_findings": sum(severity_counts.values()),
        },
        "security_by_severity": severity_counts,
        "tasks_by_status": status_counts,
        "projects": rows,
        "recent_activity": [
            {"timestamp": entry.timestamp.isoformat(), "project_id": entry.project_id, "action": entry.action, "status": entry.status, "summary": entry.summary}
            for entry in recent_activity
        ],
    }


@router.get("")
def get_report(
    days: int = Query(default=30, ge=1, le=365),
    project_id: int | None = None,
    db: Session = Depends(get_db),
) -> dict:
    return build_report(db, days, project_id)


@router.get("/export.csv")
def export_csv(
    days: int = Query(default=30, ge=1, le=365),
    project_id: int | None = None,
    db: Session = Depends(get_db),
) -> Response:
    report = build_report(db, days, project_id)
    buffer = io.StringIO(newline="")
    fields = ["project_id", "project", "path", "readiness", "github_repository", "security_status", "security_findings", "open_tasks", "last_scanned_at"]
    writer = csv.DictWriter(buffer, fieldnames=fields)
    writer.writeheader()
    writer.writerows(report["projects"])
    return Response(buffer.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": "attachment; filename=repopilot-report.csv"})


@router.get("/snapshots")
def list_snapshots(db: Session = Depends(get_db)) -> dict:
    snapshots = db.execute(select(ReportSnapshot).order_by(ReportSnapshot.created_at.desc()).limit(50)).scalars().all()
    return {"snapshots": [
        {"id": item.id, "name": item.name, "project_id": item.project_id, "period_days": item.period_days,
         "created_at": item.created_at.isoformat(), "report": json.loads(item.report_json)}
        for item in snapshots
    ]}


@router.post("/snapshots", status_code=201)
def save_snapshot(payload: ReportSnapshotCreate, db: Session = Depends(get_db)) -> dict:
    if payload.project_id is not None and db.get(Project, payload.project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    snapshot = ReportSnapshot(
        name=payload.name.strip(), project_id=payload.project_id, period_days=payload.period_days,
        report_json=json.dumps(payload.report, ensure_ascii=False, separators=(",", ":")),
    )
    db.add(snapshot)
    db.commit()
    db.refresh(snapshot)
    audit.record(db, "report.snapshot.create", f"Saved report snapshot '{snapshot.name}'", project_id=snapshot.project_id, details={"snapshot_id": snapshot.id})
    return {"id": snapshot.id, "name": snapshot.name, "project_id": snapshot.project_id, "period_days": snapshot.period_days, "created_at": snapshot.created_at.isoformat()}


@router.delete("/snapshots/{snapshot_id}")
def delete_snapshot(snapshot_id: int, db: Session = Depends(get_db)) -> dict:
    snapshot = db.get(ReportSnapshot, snapshot_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="Report snapshot not found.")
    name, project_id = snapshot.name, snapshot.project_id
    db.delete(snapshot)
    db.commit()
    audit.record(db, "report.snapshot.delete", f"Deleted report snapshot '{name}'", project_id=project_id)
    return {"deleted": True}
