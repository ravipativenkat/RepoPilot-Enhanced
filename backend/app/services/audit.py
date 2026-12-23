"""Audit log writer. Every entry is redacted before it reaches the database."""

import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.redaction import redact_text, redact_value
from app.database.models import AuditLog


def record(
    db: Session,
    action: str,
    summary: str,
    *,
    project_id: int | None = None,
    status: str = "success",
    details: dict | None = None,
    error: str | None = None,
) -> AuditLog:
    entry = AuditLog(
        project_id=project_id,
        action=action,
        status=status,
        summary=redact_text(summary),
        details_json=json.dumps(redact_value(details or {}), default=str),
        error=redact_text(error) if error else None,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


def serialize(entry: AuditLog) -> dict:
    return {
        "id": entry.id,
        "timestamp": entry.timestamp.isoformat(),
        "project_id": entry.project_id,
        "action": entry.action,
        "status": entry.status,
        "summary": entry.summary,
        "details": json.loads(entry.details_json or "{}"),
        "error": entry.error,
    }


def list_entries(
    db: Session,
    *,
    page: int = 1,
    page_size: int = 25,
    project_id: int | None = None,
    action: str | None = None,
    status: str | None = None,
) -> tuple[list[AuditLog], int]:
    query = select(AuditLog)
    if project_id is not None:
        query = query.where(AuditLog.project_id == project_id)
    if action:
        query = query.where(AuditLog.action == action)
    if status:
        query = query.where(AuditLog.status == status)
    all_rows = db.execute(query.order_by(AuditLog.timestamp.desc(), AuditLog.id.desc())).scalars().all()
    total = len(all_rows)
    start = max(page - 1, 0) * page_size
    return all_rows[start : start + page_size], total
