"""Security scan orchestration, persistence and commit/push blocking."""

from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Project, SecurityFinding, SecurityScan, utcnow
from app.repository.git import GitError, GitService
from app.security.guidance import guidance_for
from app.security.rules import SEVERITY_ORDER
from app.security.scanner import (
    Finding,
    GitleaksScanner,
    scan_commits,
    scan_directory,
    scan_staged,
)

VALID_SCOPES = ("files", "staged", "history")


class SecurityBlocked(Exception):
    """Raised when secret findings block a commit, push or publish."""

    def __init__(self, message: str, findings: list[dict], scan_id: int | None = None):
        super().__init__(message)
        self.findings = findings
        self.scan_id = scan_id


def persist_scan(
    db: Session,
    project: Project,
    scope: str,
    outcome,
    *,
    tool: str,
    files_scanned: int | None = None,
) -> SecurityScan:
    scan = SecurityScan(
        project_id=project.id,
        scope=scope,
        status="completed",
        tool=tool,
        finished_at=utcnow(),
        files_scanned=outcome.files_scanned if files_scanned is None else files_scanned,
        skipped_files=outcome.skipped_files,
        findings_count=len(outcome.findings),
    )
    db.add(scan)
    db.flush()
    for f in outcome.findings:
        db.add(
            SecurityFinding(
                scan_id=scan.id,
                project_id=project.id,
                rule_id=f.rule_id,
                category=f.category,
                severity=f.severity,
                file_path=f.file_path,
                line=f.line,
                masked_excerpt=f.masked_excerpt,
                commit_sha=f.commit_sha,
            )
        )
    project.last_scanned_at = utcnow()
    db.commit()
    db.refresh(scan)
    return scan


def run_scan(
    db: Session,
    project: Project,
    path: Path,
    scope: str,
    git: GitService,
    *,
    use_gitleaks: bool = True,
    max_files: int = 20_000,
    max_bytes: int = 1_000_000,
    max_history_commits: int = 200,
) -> tuple[SecurityScan, list[str]]:
    """Run a scan of the given scope and store the result. Returns (scan, notes)."""
    if scope not in VALID_SCOPES:
        raise ValueError(f"Unsupported scan scope: {scope}")
    notes: list[str] = []
    gitleaks = GitleaksScanner()
    gitleaks_ran = False

    if scope == "files":
        outcome = scan_directory(path, max_files=max_files, max_bytes=max_bytes)
        if use_gitleaks and gitleaks.available():
            extra, note = gitleaks.scan_directory(path)
            gitleaks_ran = True
            outcome.findings.extend(Finding(**f) if isinstance(f, dict) else f for f in extra)
            outcome.findings = _dedupe_against(outcome.findings)
            if note:
                notes.append(note)
    elif scope == "staged":
        if not git.is_repo(path):
            raise ValueError("Project is not a Git repository.")
        outcome = scan_staged(path, git)
    else:
        if not git.is_repo(path) or not git.has_commits(path):
            raise ValueError("Project has no Git commits to scan.")
        shas = git.commits_ahead(path, None, limit=max_history_commits)
        if not shas:
            raise ValueError("No commits found to scan.")
        outcome = scan_commits(path, git, shas)
        if scope == "history" and gitleaks.available() and use_gitleaks:
            # Gitleaks history scanning is available via the CLI but only run on demand.
            notes.append("Gitleaks history mode was skipped; built-in history scan was used.")

    outcome.notes = outcome.notes + notes
    tool = "builtin+gitleaks" if gitleaks_ran else "builtin"
    scan = persist_scan(db, project, scope, outcome, tool=tool)
    return scan, outcome.notes


def _dedupe_against(findings: list[Finding]) -> list[Finding]:
    seen: set[tuple] = set()
    unique: list[Finding] = []
    for f in findings:
        key = (f.file_path, f.line)
        if key in seen:
            continue
        seen.add(key)
        unique.append(f)
    return unique


def serialize_finding(f: SecurityFinding, include_guidance: bool = True) -> dict:
    data = {
        "id": f.id,
        "scan_id": f.scan_id,
        "rule_id": f.rule_id,
        "category": f.category,
        "severity": f.severity,
        "file_path": f.file_path,
        "line": f.line,
        "masked_excerpt": f.masked_excerpt,
        "commit_sha": f.commit_sha,
    }
    if include_guidance:
        data["guidance"] = guidance_for(f.rule_id)
    return data


def serialize_scan(scan: SecurityScan, include_findings: bool = True) -> dict:
    findings = sorted(scan.findings, key=lambda f: (-SEVERITY_ORDER.get(f.severity, 0), f.file_path, f.line))
    data = {
        "id": scan.id,
        "project_id": scan.project_id,
        "scope": scan.scope,
        "status": scan.status,
        "tool": scan.tool,
        "started_at": scan.started_at.isoformat() if scan.started_at else None,
        "finished_at": scan.finished_at.isoformat() if scan.finished_at else None,
        "files_scanned": scan.files_scanned,
        "skipped_files": scan.skipped_files,
        "findings_count": scan.findings_count,
        "severity_counts": severity_counts(findings),
    }
    if include_findings:
        data["findings"] = [serialize_finding(f) for f in findings]
    return data


def severity_counts(findings: list) -> dict:
    counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for f in findings:
        severity = f.severity if isinstance(f, SecurityFinding) else f.get("severity")
        if severity in counts:
            counts[severity] += 1
    return counts


PROJECT_SCAN_SCOPES = ("files", "history")


def latest_scan(db: Session, project_id: int) -> SecurityScan | None:
    """Most recent project-level scan. Staged commit-gate snapshots are used only as a fallback,
    so a clean-staging check can never hide earlier findings."""
    scan = db.execute(
        select(SecurityScan)
        .where(SecurityScan.project_id == project_id, SecurityScan.scope.in_(PROJECT_SCAN_SCOPES))
        .order_by(SecurityScan.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    if scan is None:
        scan = db.execute(
            select(SecurityScan).where(SecurityScan.project_id == project_id).order_by(SecurityScan.id.desc()).limit(1)
        ).scalar_one_or_none()
    return scan


def list_scans(db: Session, project_id: int, limit: int = 30) -> list[SecurityScan]:
    return list(
        db.execute(
            select(SecurityScan).where(SecurityScan.project_id == project_id).order_by(SecurityScan.id.desc()).limit(limit)
        ).scalars()
    )


def latest_findings(db: Session, project_id: int) -> list[SecurityFinding]:
    scan = latest_scan(db, project_id)
    if scan is None:
        return []
    return list(db.execute(select(SecurityFinding).where(SecurityFinding.scan_id == scan.id)).scalars())


def security_summary(db: Session, project_id: int) -> dict:
    scan = latest_scan(db, project_id)
    if scan is None:
        return {"status": "not_scanned", "findings_count": 0, "severity_counts": severity_counts([]),
                "last_scan_at": None, "scan_id": None, "scope": None}
    findings = list(db.execute(select(SecurityFinding).where(SecurityFinding.scan_id == scan.id)).scalars())
    counts = severity_counts(findings)
    if counts["critical"] or counts["high"]:
        level = "action_required"
    elif counts["medium"] or counts["low"]:
        level = "review"
    else:
        level = "clean"
    return {
        "status": level,
        "findings_count": scan.findings_count,
        "severity_counts": counts,
        "last_scan_at": scan.finished_at.isoformat() if scan.finished_at else scan.started_at.isoformat(),
        "scan_id": scan.id,
        "scope": scan.scope,
    }


def ensure_clean(findings: list[Finding], bypass: bool, reason: str | None) -> None:
    """Raise SecurityBlocked unless there are no findings or an audited bypass was given."""
    if not findings:
        return
    if bypass and reason and reason.strip():
        return
    payload = [
        {
            "rule_id": f.rule_id, "category": f.category, "severity": f.severity,
            "file_path": f.file_path, "line": f.line, "masked_excerpt": f.masked_excerpt,
            "commit_sha": f.commit_sha, "guidance": guidance_for(f.rule_id),
        }
        for f in findings
    ]
    payload.sort(key=lambda f: -SEVERITY_ORDER.get(f["severity"], 0))
    raise SecurityBlocked("Security Guardian blocked this action because potential secrets were found.", payload)


def watchlist(path: Path, git: GitService) -> dict:
    """Report sensitive files that are tracked or present but not ignored."""
    from app.security.rules import is_sensitive_path

    result = {"tracked_sensitive": [], "untracked_sensitive": [], "ignored_ok": True}
    if not git.is_repo(path):
        return result
    for rel in git.tracked_files(path):
        if is_sensitive_path(rel):
            result["tracked_sensitive"].append(rel)
    for rel in git.untracked_files(path):
        if is_sensitive_path(rel):
            result["untracked_sensitive"].append(rel)
    result["ignored_ok"] = not result["tracked_sensitive"]
    return result
