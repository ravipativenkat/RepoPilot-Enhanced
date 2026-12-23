"""Commit, push and GitHub publish workflows with the Security Guardian gate."""

from sqlalchemy.orm import Session

from app.core.redaction import redact_text
from app.database.models import Project
from app.github.service import GitHubError, GitHubService, parse_github_remote, resolve_token_for_active_profile, sanitize_repo_name
from app.repository.git import GitError, GitService
from app.security import service as security_service
from app.security.scanner import ScanOutcome, scan_commits, scan_staged
from app.security.service import SecurityBlocked, ensure_clean
from app.services import audit, policy, settings_store
from app.services.projects import refresh_detection
from app.services.roots import ensure_project_allowed


class WorkflowError(Exception):
    def __init__(self, message: str, status_code: int = 400, code: str = "workflow_error"):
        super().__init__(redact_text(message))
        self.status_code = status_code
        self.code = code


def _mode(db: Session) -> str:
    return settings_store.get_setting(db, "operating_mode") or "semi_automatic"


def init_repository(db: Session, project: Project, git: GitService, default_branch: str | None, confirm: bool) -> dict:
    mode = _mode(db)
    policy.require_confirmation(mode, confirm, action="Initializing Git")
    path = ensure_project_allowed(db, project)
    if not git.is_available():
        raise WorkflowError("Git is not installed or not on PATH. Install Git for Windows and restart the backend.", 503, "git_missing")
    branch = (default_branch or settings_store.get_setting(db, "default_branch") or "main").strip()
    _validate_branch_name(branch)
    if git.is_repo(path):
        raise WorkflowError("Project is already a Git repository.", 409, "already_repo")
    try:
        git.init(path, branch)
    except GitError as exc:
        audit.record(db, "git.init", "Git initialization failed", project_id=project.id, status="failed", error=str(exc))
        raise WorkflowError(str(exc), 502, "git_failed") from exc
    user = git.check_user_config(path)
    audit.record(db, "git.init", f"Initialized Git repository with default branch '{branch}'", project_id=project.id,
                 details={"branch": branch, "git_user_configured": user["configured"]})
    refresh_detection(db, project, git)
    return {"branch": branch, "is_git_repo": True, "user_configured": user["configured"], "user_name": user["name"], "user_email": user["email"]}


def configure_git_user(db: Session, project: Project, git: GitService, name: str, email: str) -> dict:
    path = ensure_project_allowed(db, project)
    if not git.is_repo(path):
        raise WorkflowError("Initialize Git before configuring the repository user.", 409, "not_a_repo")
    name, email = (name or "").strip(), (email or "").strip()
    if not name or len(name) > 100:
        raise WorkflowError("Git user name is required (up to 100 characters).")
    if not _valid_email(email):
        raise WorkflowError("A valid Git user email is required.")
    git.config_set_local(path, "user.name", name)
    git.config_set_local(path, "user.email", email)
    audit.record(db, "git.configure_user", f"Set repository Git author to {name} <{email}>", project_id=project.id,
                 details={"name": name, "email": email})
    return git.check_user_config(path)


def _valid_email(email: str) -> bool:
    if len(email) > 254 or "@" not in email or " " in email:
        return False
    local, _, domain = email.rpartition("@")
    return bool(local) and "." in domain and not domain.startswith(".") and not domain.endswith(".")


def _validate_branch_name(branch: str) -> None:
    if not branch or len(branch) > 100 or branch.startswith(("-", "/", ".")) or branch.endswith(("/", ".", ".lock")):
        raise WorkflowError("Invalid branch name.")
    if ".." in branch or "//" in branch or any(ch in branch for ch in " ~^:?*[\\\""):
        raise WorkflowError("Invalid branch name.")


def _github_push_error(exc: GitError, remote_url: str | None, repo_name: str | None = None) -> tuple[str, str]:
    """Turn common GitHub auth failures into an actionable permission message."""
    message = redact_text(str(exc))
    is_github = bool(parse_github_remote(remote_url))
    lower = message.lower()
    permission_denied = any(
        marker in lower
        for marker in ("permission to ", "write access to repository not granted", "authentication failed", "403", "repository not found", "access denied")
    )
    if is_github and permission_denied:
        repo_text = f" for {repo_name}" if repo_name else " for this repository"
        remote = (remote_url or "").lower()
        if remote.startswith("https://github.com/"):
            auth_hint = (
                "Use a fine-grained token with this repository selected and Contents: Read and write, or "
                "sign in again with GitHub CLI and approve its repo access. Your GitHub account must also "
                "have write access to the repository."
            )
        else:
            auth_hint = (
                "This remote uses SSH, so the connected personal access token is not used for this push. "
                "Register an SSH key with write access to the repository, or change the remote to HTTPS "
                "to use the connected token."
            )
        return (
            "GitHub refused the code push" + repo_text + ". " + auth_hint + " If this happened during Publish, the repository "
            "may already exist; use Push to retry instead of publishing again.",
            "github_push_permissions",
        )
    return message, "push_failed"


def commit_changes(
    db: Session,
    project: Project,
    git: GitService,
    *,
    message: str,
    include_all: bool = True,
    bypass: bool = False,
    reason: str | None = None,
    confirm: bool = False,
) -> dict:
    mode = _mode(db)
    policy.require_confirmation(mode, confirm, action="Committing")
    message = (message or "").strip()
    if not message:
        raise WorkflowError("Commit message is required.", 400, "message_required")
    if len(message) > 2000:
        raise WorkflowError("Commit message is too long (2000 characters max).", 400, "message_too_long")
    path = ensure_project_allowed(db, project)
    if not git.is_repo(path):
        raise WorkflowError("Project is not a Git repository. Initialize Git first.", 409, "not_a_repo")
    user = git.check_user_config(path)
    if not user["configured"]:
        raise WorkflowError(
            "Git user.name and user.email are not configured for this repository. Set them before committing.",
            409, "git_user_missing",
        )
    if include_all:
        git.add_all(path)
    staged = git.staged_files(path)
    if not staged:
        raise WorkflowError("Nothing to commit: no staged changes were found.", 400, "nothing_staged")

    outcome = scan_staged(path, git)
    scan = security_service.persist_scan(db, project, "staged", outcome, tool="builtin")
    try:
        ensure_clean(outcome.findings, bypass, reason)
    except SecurityBlocked as exc:
        exc.scan_id = scan.id
        audit.record(
            db, "git.commit",
            f"Commit blocked: {len(outcome.findings)} potential secret(s) in staged changes",
            project_id=project.id, status="blocked",
            details={"scan_id": scan.id, "rules": sorted({f.rule_id for f in outcome.findings}),
                     "files": sorted({f.file_path for f in outcome.findings})},
        )
        raise

    try:
        sha = git.commit(path, message)
    except GitError as exc:
        audit.record(db, "git.commit", "Git commit failed", project_id=project.id, status="failed", error=str(exc))
        raise WorkflowError(str(exc), 502, "git_failed") from exc
    branch = git.current_branch(path)
    audit.record(
        db, "git.commit", f"Committed {len(staged)} file(s) on {branch}", project_id=project.id,
        details={"sha": sha, "files": len(staged), "security_bypassed": bool(outcome.findings),
                 "bypass_reason": reason if outcome.findings else None},
    )
    refresh_detection(db, project, git)
    return {
        "sha": sha, "branch": branch, "files_committed": len(staged), "message": message,
        "security": {"scan_id": scan.id, "findings_count": len(outcome.findings), "bypassed": bool(outcome.findings)},
    }


def push_branch(
    db: Session,
    project: Project,
    git: GitService,
    *,
    remote: str = "origin",
    branch: str | None = None,
    bypass: bool = False,
    reason: str | None = None,
    confirm: bool = False,
    token: str | None = None,
) -> dict:
    mode = _mode(db)
    policy.require_confirmation(mode, confirm, action="Pushing")
    path = ensure_project_allowed(db, project)
    if not git.is_repo(path):
        raise WorkflowError("Project is not a Git repository.", 409, "not_a_repo")
    if not git.has_commits(path):
        raise WorkflowError("There are no commits to push yet.", 400, "no_commits")
    branch = branch or git.current_branch(path)
    if not branch:
        raise WorkflowError("Could not determine the current branch.", 400, "no_branch")
    _validate_branch_name(branch)
    if not git.remote_url(path, remote):
        raise WorkflowError(
            f"No '{remote}' remote is configured. Publish to GitHub first or add a remote.", 409, "no_remote"
        )
    upstream = git.upstream(path, branch)
    shas = git.commits_ahead(path, upstream)
    outcome = scan_commits(path, git, shas) if shas else ScanOutcome()
    scan = security_service.persist_scan(db, project, "history", outcome, tool="builtin") if shas else None
    try:
        ensure_clean(outcome.findings, bypass, reason)
    except SecurityBlocked as exc:
        exc.scan_id = scan.id if scan else None
        audit.record(
            db, "git.push",
            f"Push blocked: {len(outcome.findings)} potential secret(s) in {len(shas)} commit(s) to push",
            project_id=project.id, status="blocked",
            details={"scan_id": scan.id if scan else None, "remote": remote, "branch": branch,
                     "rules": sorted({f.rule_id for f in outcome.findings})},
        )
        raise
    try:
        output = git.push(path, remote, branch, set_upstream=upstream is None, token=token)
    except GitError as exc:
        audit.record(db, "git.push", f"Push to {remote}/{branch} failed", project_id=project.id, status="failed", error=str(exc))
        detail, code = _github_push_error(exc, git.remote_url(path, remote))
        raise WorkflowError(detail, 502, code) from exc
    audit.record(
        db, "git.push", f"Pushed {len(shas)} commit(s) to {remote}/{branch}", project_id=project.id,
        details={"remote": remote, "branch": branch, "commits": len(shas),
                 "security_bypassed": bool(outcome.findings), "bypass_reason": reason if outcome.findings else None},
    )
    refresh_detection(db, project, git)
    return {
        "remote": remote, "branch": branch, "output": redact_text(output), "commits_pushed": len(shas),
        "security": {"scan_id": scan.id if scan else None, "findings_count": len(outcome.findings),
                     "bypassed": bool(outcome.findings)},
    }


def publish_to_github(
    db: Session,
    project: Project,
    git: GitService,
    gh: GitHubService,
    *,
    repo_name: str,
    visibility: str = "private",
    description: str = "",
    confirm: bool = False,
    bypass: bool = False,
    reason: str | None = None,
) -> dict:
    if not confirm:
        raise policy.ConfirmationRequired("Publishing to GitHub always requires explicit approval.")
    if visibility not in ("private", "public"):
        raise WorkflowError("Visibility must be 'private' or 'public'.", 400, "bad_visibility")
    path = ensure_project_allowed(db, project)
    if not git.is_repo(path):
        raise WorkflowError("Initialize Git before publishing.", 409, "not_a_repo")
    if not git.has_commits(path):
        raise WorkflowError("Commit your files before publishing.", 400, "no_commits")
    branch = git.current_branch(path)
    if not branch:
        raise WorkflowError("Could not determine the current branch.", 400, "no_branch")
    _validate_branch_name(branch)
    if git.remote_url(path, "origin"):
        raise WorkflowError(
            "An 'origin' remote already exists for this project. Use Commit and Push instead.", 409, "remote_exists"
        )
    name = sanitize_repo_name(repo_name or project.name)
    token, _source = resolve_token_for_active_profile(gh)
    if not token:
        raise GitHubError(
            "GitHub is not connected. Sign in with the GitHub CLI (gh auth login) or set REPOPILOT_GITHUB_TOKEN.",
            400, "github_not_connected",
        )
    shas = git.commits_ahead(path, None)
    outcome = scan_commits(path, git, shas)
    scan = security_service.persist_scan(db, project, "history", outcome, tool="builtin")
    try:
        ensure_clean(outcome.findings, bypass, reason)
    except SecurityBlocked as exc:
        exc.scan_id = scan.id
        audit.record(
            db, "github.publish",
            f"Publish blocked: {len(outcome.findings)} potential secret(s) in commit history",
            project_id=project.id, status="blocked",
            details={"scan_id": scan.id, "repo_name": name, "rules": sorted({f.rule_id for f in outcome.findings})},
        )
        raise
    try:
        repo = gh.create_repo(token, name, private=(visibility == "private"), description=description or project.description or "")
    except GitHubError as exc:
        audit.record(db, "github.publish", f"GitHub repository creation failed for '{name}'", project_id=project.id,
                     status="failed", error=str(exc))
        raise
    try:
        git.add_remote(path, "origin", repo["clone_url"])
    except GitError as exc:
        audit.record(db, "github.publish", "Repository created but the origin remote could not be added",
                     project_id=project.id, status="failed", error=str(exc))
        raise WorkflowError(
            f"Repository {repo['full_name']} was created on GitHub, but the origin remote could not be added: {exc}",
            502, "remote_failed",
        ) from exc
    project.github_full_name = repo["full_name"]
    project.github_html_url = repo["html_url"]
    project.github_visibility = repo["visibility"]
    db.commit()
    try:
        git.push(path, "origin", branch, set_upstream=True, token=token)
    except GitError as exc:
        audit.record(
            db, "github.publish", f"Repository {repo['full_name']} created, but pushing failed",
            project_id=project.id, status="failed", error=str(exc),
            details={"full_name": repo["full_name"], "html_url": repo["html_url"]},
        )
        detail, code = _github_push_error(exc, repo["clone_url"], repo["full_name"])
        if code == "push_failed":
            detail = (
                f"Repository {repo['full_name']} was created on GitHub, but pushing failed: {detail}. "
                "Fix the problem and use Push to retry."
            )
        else:
            detail = f"Repository {repo['full_name']} was created on GitHub. {detail}"
        raise WorkflowError(detail, 502, code) from exc
    audit.record(
        db, "github.publish", f"Published to {repo['full_name']} ({repo['visibility']})",
        project_id=project.id,
        details={"full_name": repo["full_name"], "visibility": repo["visibility"], "branch": branch,
                 "commits": len(shas), "security_bypassed": bool(outcome.findings),
                 "bypass_reason": reason if outcome.findings else None},
    )
    refresh_detection(db, project, git)
    return {
        "repository": repo, "branch": branch, "commits_pushed": len(shas),
        "security": {"scan_id": scan.id, "findings_count": len(outcome.findings), "bypassed": bool(outcome.findings)},
    }
