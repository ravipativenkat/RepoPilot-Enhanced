"""Security Center endpoints."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.models import Project
from app.database.session import get_db
from app.schemas import ScanRequest
from app.security import service as security_service
from app.security.audit import audit_project
from app.security.scanner import Finding, ScanOutcome
from app.security.guidance import SECURITY_GITIGNORE_ENTRIES
from app.security.rules import SEVERITY_ORDER
from app.security.scanner import GitleaksScanner
from app.services import audit
from app.services.projects import get_git
from app.services.roots import ensure_project_allowed

router = APIRouter(prefix="/projects/{project_id}/security", tags=["security"])


def _project(db: Session, project_id: int) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    return project


@router.post("/scan")
def run_project_scan(project_id: int, payload: ScanRequest, db: Session = Depends(get_db)) -> dict:
    project = _project(db, project_id)
    path = ensure_project_allowed(db, project)
    settings = get_settings()
    try:
        scan, notes = security_service.run_scan(
            db, project, path, payload.scope, get_git(db),
            use_gitleaks=payload.use_gitleaks,
            max_files=settings.max_scan_files,
            max_bytes=settings.max_scan_file_bytes,
            max_history_commits=settings.max_history_commits,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    audit.record(
        db, "security.scan",
        f"Security scan ({payload.scope}) of '{project.name}': {scan.files_scanned} file(s), {scan.findings_count} finding(s)",
        project_id=project.id,
        details={"scan_id": scan.id, "scope": scan.scope, "tool": scan.tool,
                 "files_scanned": scan.files_scanned, "findings_count": scan.findings_count},
    )
    view = security_service.serialize_scan(scan)
    view["notes"] = notes
    return view


@router.post("/audit")
def run_project_audit(project_id: int, db: Session = Depends(get_db)) -> dict:
    """Run the built-in secret scan plus a read-only static security review."""
    project = _project(db, project_id)
    path = ensure_project_allowed(db, project)
    settings = get_settings()
    git = get_git(db)
    file_scan, file_notes = security_service.run_scan(
        db, project, path, "files", git, use_gitleaks=True,
        max_files=settings.max_scan_files, max_bytes=settings.max_scan_file_bytes,
        max_history_commits=settings.max_history_commits,
    )
    findings = [
        Finding(rule_id=item.rule_id, category=item.category, severity=item.severity,
                file_path=item.file_path, line=item.line, masked_excerpt=item.masked_excerpt,
                commit_sha=item.commit_sha)
        for item in file_scan.findings
    ]
    notes = list(file_notes)
    scan_ids = [file_scan.id]
    if git.is_repo(path) and git.has_commits(path):
        try:
            history_scan, history_notes = security_service.run_scan(
                db, project, path, "history", git, use_gitleaks=False,
                max_files=settings.max_scan_files, max_bytes=settings.max_scan_file_bytes,
                max_history_commits=settings.max_history_commits,
            )
            findings.extend(
                Finding(rule_id=item.rule_id, category=item.category, severity=item.severity,
                        file_path=item.file_path, line=item.line, masked_excerpt=item.masked_excerpt,
                        commit_sha=item.commit_sha)
                for item in history_scan.findings
            )
            notes.extend(history_notes)
            scan_ids.append(history_scan.id)
        except ValueError as exc:
            notes.append(f"Commit history was not checked: {exc}")
    deduped = []
    seen = set()
    for finding in findings:
        key = (finding.rule_id, finding.file_path, finding.line, finding.commit_sha)
        if key not in seen:
            seen.add(key)
            deduped.append(finding)
    combined_scan = ScanOutcome(findings=deduped, files_scanned=file_scan.files_scanned)
    report = audit_project(path, git, combined_scan)
    report["scan_ids"] = scan_ids
    report["notes"] = notes
    audit.record(
        db, "security.audit", f"Security audit of '{project.name}': {report['counts']['finding']} finding(s), {report['counts']['manual_review']} manual check(s)",
        project_id=project.id,
        details={"scan_ids": scan_ids, "files_reviewed": report["files_reviewed"], "counts": report["counts"]},
    )
    return report


@router.get("/overview")
def security_overview(project_id: int, db: Session = Depends(get_db)) -> dict:
    project = _project(db, project_id)
    path = ensure_project_allowed(db, project)
    latest = security_service.latest_scan(db, project.id)
    git = get_git(db)
    return {
        "project_id": project.id,
        "summary": security_service.security_summary(db, project.id),
        "latest_scan": security_service.serialize_scan(latest) if latest else None,
        "watchlist": security_service.watchlist(path, git),
        "suggested_gitignore": SECURITY_GITIGNORE_ENTRIES,
        "gitleaks": {"installed": GitleaksScanner().available()},
    }


@router.get("/scans")
def security_scans(project_id: int, db: Session = Depends(get_db)) -> dict:
    project = _project(db, project_id)
    scans = security_service.list_scans(db, project.id)
    return {"scans": [security_service.serialize_scan(s, include_findings=False) for s in scans]}


@router.get("/scans/{scan_id}")
def security_scan_detail(project_id: int, scan_id: int, db: Session = Depends(get_db)) -> dict:
    project = _project(db, project_id)
    scans = [s for s in security_service.list_scans(db, project.id, limit=500) if s.id == scan_id]
    if not scans:
        raise HTTPException(status_code=404, detail="Scan not found for this project.")
    return security_service.serialize_scan(scans[0])


@router.get("/severity-order")
def severity_order() -> dict:
    return {"order": sorted(SEVERITY_ORDER, key=lambda k: -SEVERITY_ORDER[k])}
