"""Repository automation endpoints: preview/apply plans and Git operations."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.redaction import redact_text
from app.api.github import get_github_service
from app.database.models import OperationPlan, Project
from app.database.session import get_db
from app.detectors.engine import apply_overrides
from app.github.service import GitHubService, resolve_token_for_active_profile
from app.repository.automation import (
    PlanError,
    apply_plan,
    build_recommendations,
    create_plan,
    serialize_plan,
)
from app.repository.git import GitError
from app.schemas import CommitRequest, GitBranchRequest, GitFetchRequest, GitInitRequest, GitUserRequest, PlanApply, PlanCreate, PushRequest
from app.services import audit, policy, settings_store
from app.services.projects import get_git, load_detection, load_overrides, refresh_detection
from app.services.roots import ensure_project_allowed
from app.services.workflow import (
    commit_changes,
    configure_git_user,
    init_repository,
    push_branch,
)

router = APIRouter(tags=["automation"])


def _project(db: Session, project_id: int) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    return project


def _detection_with_overrides(project: Project) -> dict:
    detection = load_detection(project)
    return apply_overrides(detection, load_overrides(project)) if detection else {}


@router.post("/projects/{project_id}/plans", status_code=201)
def create_project_plan(project_id: int, payload: PlanCreate, db: Session = Depends(get_db)) -> dict:
    project = _project(db, project_id)
    path = ensure_project_allowed(db, project)
    detection = _detection_with_overrides(project)
    if not detection:
        detection = refresh_detection(db, project)
    plan = create_plan(db, project, path, detection, payload.kind, payload.options)
    plan_view = serialize_plan(plan)
    audit.record(
        db, "automation.preview", f"Prepared {payload.kind} preview for '{project.name}'",
        project_id=project.id,
        details={"plan_id": plan.id, "files": [{"path": f["path"], "action": f["action"]} for f in plan_view["files"]]},
    )
    return plan_view


@router.get("/plans/{plan_id}")
def get_plan(plan_id: str, db: Session = Depends(get_db)) -> dict:
    plan = db.get(OperationPlan, plan_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="Preview not found.")
    return serialize_plan(plan)


@router.post("/plans/{plan_id}/apply")
def apply_project_plan(plan_id: str, payload: PlanApply, db: Session = Depends(get_db)) -> dict:
    plan = db.get(OperationPlan, plan_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="Preview not found.")
    project = _project(db, plan.project_id)
    mode = settings_store.get_setting(db, "operating_mode")
    policy.require_confirmation(mode, payload.confirm, action="Applying file changes")
    path = ensure_project_allowed(db, project)
    results = apply_plan(db, plan, path)
    audit.record(
        db, "automation.apply", f"Applied {plan.kind} plan for '{project.name}'",
        project_id=project.id,
        details={"plan_id": plan.id, "results": results},
    )
    refresh_detection(db, project)
    return {"plan": serialize_plan(plan, include_content=False), "results": results}


@router.get("/projects/{project_id}/git/status")
def git_status(project_id: int, db: Session = Depends(get_db)) -> dict:
    project = _project(db, project_id)
    path = ensure_project_allowed(db, project)
    git = get_git(db)
    is_repo = git.is_repo(path)
    status = {
        "git_installed": git.is_available(),
        "is_repo": is_repo,
        "branch": None,
        "staged": [],
        "unstaged": [],
        "untracked": [],
        "has_commits": False,
        "user": {"configured": False, "name": None, "email": None},
        "remotes": [],
        "upstream": None,
        "commits_ahead": 0,
        "recent_commits": [],
    }
    if not is_repo:
        return status
    branch = git.current_branch(path)
    status["branch"] = branch
    staged = git.staged_files(path)
    unstaged = git.unstaged_files(path)
    untracked = git.untracked_files(path)
    status["staged"] = staged[:500]
    status["unstaged"] = unstaged[:500]
    status["untracked"] = untracked[:500]
    status["has_commits"] = git.has_commits(path)
    user = git.check_user_config(path)
    status["user"] = user
    status["remotes"] = git.remotes(path)
    if branch and git.remote_url(path, "origin"):
        upstream = git.upstream(path, branch)
        status["upstream"] = upstream
        status["commits_ahead"] = len(git.commits_ahead(path, upstream)) if status["has_commits"] else 0
    status["recent_commits"] = git.log(path, limit=10)
    return status


@router.post("/projects/{project_id}/git/init")
def git_init(project_id: int, payload: GitInitRequest, db: Session = Depends(get_db)) -> dict:
    project = _project(db, project_id)
    return init_repository(db, project, get_git(db), payload.default_branch, payload.confirm)


@router.post("/projects/{project_id}/git/user")
def git_user(project_id: int, payload: GitUserRequest, db: Session = Depends(get_db)) -> dict:
    project = _project(db, project_id)
    return configure_git_user(db, project, get_git(db), payload.name, payload.email)


@router.post("/projects/{project_id}/git/commit")
def git_commit(project_id: int, payload: CommitRequest, db: Session = Depends(get_db)) -> dict:
    project = _project(db, project_id)
    return commit_changes(
        db, project, get_git(db),
        message=payload.message, include_all=payload.include_all,
        bypass=payload.bypass_security, reason=payload.bypass_reason, confirm=payload.confirm,
    )


@router.post("/projects/{project_id}/git/push")
def git_push(
    project_id: int,
    payload: PushRequest,
    db: Session = Depends(get_db),
    gh: GitHubService = Depends(get_github_service),
) -> dict:
    project = _project(db, project_id)
    token, _source = resolve_token_for_active_profile(gh)
    return push_branch(
        db, project, get_git(db),
        remote=payload.remote, branch=payload.branch,
        bypass=payload.bypass_security, reason=payload.bypass_reason, confirm=payload.confirm,
        token=token,
    )


@router.get("/projects/{project_id}/git/commits")
def git_commits(project_id: int, limit: int = 20, db: Session = Depends(get_db)) -> dict:
    project = _project(db, project_id)
    path = ensure_project_allowed(db, project)
    git = get_git(db)
    if not git.is_repo(path):
        return {"commits": []}
    limit = max(1, min(limit, 100))
    return {"commits": git.log(path, limit=limit)}


@router.get("/projects/{project_id}/git/remotes")
def git_remotes(project_id: int, db: Session = Depends(get_db)) -> dict:
    project = _project(db, project_id)
    path = ensure_project_allowed(db, project)
    git = get_git(db)
    if not git.is_repo(path):
        return {"remotes": []}
    return {"remotes": [{"name": r["name"], "url": redact_text(r["url"])} for r in git.remotes(path)]}


@router.post("/projects/{project_id}/git/branch")
def git_branch(project_id: int, payload: GitBranchRequest, db: Session = Depends(get_db)) -> dict:
    project = _project(db, project_id)
    path = ensure_project_allowed(db, project)
    git = get_git(db)
    if not git.is_repo(path):
        raise HTTPException(status_code=409, detail="Initialize Git before managing branches.")
    name = payload.name.strip()
    if not name or name.startswith("-"):
        raise HTTPException(status_code=400, detail="Enter a valid branch name.")
    mode = settings_store.get_setting(db, "operating_mode")
    policy.require_confirmation(mode, payload.confirm, action=f"Git branch {payload.action}")
    checked = git.run(["check-ref-format", "--branch", name], path, check=False)
    if checked.returncode != 0:
        raise HTTPException(status_code=400, detail="Git rejected this branch name.")
    branches = git.run(["for-each-ref", "--format=%(refname:short)", "refs/heads"], path).stdout.splitlines()
    if payload.action == "create":
        if name in branches:
            raise HTTPException(status_code=409, detail=f"Branch '{name}' already exists.")
        git.run(["switch", "-c", name], path)
    else:
        if name not in branches:
            raise HTTPException(status_code=404, detail=f"Local branch '{name}' was not found. Fetch the remote first.")
        dirty = git.status_porcelain(path)
        if dirty:
            files = sorted({file_path for _status, file_path in dirty})[:8]
            raise HTTPException(status_code=409, detail="Commit or stash your working tree changes before switching branches: " + ", ".join(files))
        git.run(["switch", name], path)
    verb = "created" if payload.action == "create" else "switched to"
    audit.record(db, f"git.branch.{payload.action}", f"{verb.title()} branch '{name}'", project_id=project.id, details={"branch": name})
    return {"branch": git.current_branch(path), "branches": git.run(["for-each-ref", "--format=%(refname:short)", "refs/heads"], path).stdout.splitlines()}


@router.post("/projects/{project_id}/git/fetch")
def git_fetch(project_id: int, payload: GitFetchRequest, db: Session = Depends(get_db)) -> dict:
    project = _project(db, project_id)
    path = ensure_project_allowed(db, project)
    git = get_git(db)
    if not git.is_repo(path):
        raise HTTPException(status_code=409, detail="Initialize Git before fetching branches.")
    remote = payload.remote.strip()
    remotes = {item["name"] for item in git.remotes(path)}
    if remote not in remotes:
        raise HTTPException(status_code=404, detail=f"Remote '{remote}' was not found.")
    mode = settings_store.get_setting(db, "operating_mode")
    policy.require_confirmation(mode, payload.confirm, action=f"Fetching from {remote}")
    result = git.run(["fetch", "--prune", remote], path)
    audit.record(db, "git.fetch", f"Fetched branches from '{remote}'", project_id=project.id)
    return {"remote": remote, "message": (result.stdout + result.stderr).strip() or "Remote branches updated."}
