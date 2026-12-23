"""GitHub sign-in, pull request and publish endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.profile import set_active_profile
from app.database.models import Project
from app.database.session import activate_profile, get_db
from app.github.service import GitHubError, GitHubService, parse_github_remote, resolve_token_for_active_profile
from app.repository.git import GitService
from app.schemas import GitHubTokenConnectRequest, PublishRequest, PullRequestCreate
from app.services import audit, policy, settings_store
from app.services.projects import get_git, serialize_project
from app.services.roots import ensure_project_allowed
from app.services.workflow import publish_to_github

router = APIRouter(tags=["github"])


def get_github_service() -> GitHubService:
    return GitHubService()


@router.get("/github/status")
def github_status(gh: GitHubService = Depends(get_github_service)) -> dict:
    return gh.status()


@router.post("/github/connect/token")
def connect_github_token(payload: GitHubTokenConnectRequest, gh: GitHubService = Depends(get_github_service)) -> dict:
    return gh.connect_token(payload.token)


@router.post("/github/connect/cli")
def connect_github_cli(gh: GitHubService = Depends(get_github_service)) -> dict:
    return gh.start_cli_login()


@router.post("/github/activate")
def activate_github_profile(gh: GitHubService = Depends(get_github_service)) -> dict:
    status = gh.status()
    account_id = status.get("account_id")
    if not status.get("authenticated") or not account_id:
        raise HTTPException(status_code=401, detail="GitHub is not connected. Sign in with GitHub CLI or a personal access token first.")
    activate_profile(account_id)
    status["profile_active"] = True
    return status


@router.post("/github/disconnect")
def disconnect_github(gh: GitHubService = Depends(get_github_service)) -> dict:
    gh.disconnect_session()
    set_active_profile(None)
    return gh.status()


def _repository_name(db: Session, project: Project) -> str:
    if project.github_full_name:
        return project.github_full_name
    path = ensure_project_allowed(db, project)
    remote = get_git(db).remote_url(path, "origin")
    full_name = parse_github_remote(remote)
    if not full_name:
        raise HTTPException(status_code=409, detail="Connect this project to a GitHub repository first, or publish it from the Automation tab.")
    return full_name


@router.get("/projects/{project_id}/github/pulls")
def list_project_pulls(
    project_id: int,
    state: str = Query(default="open", pattern="^(open|closed|all)$"),
    db: Session = Depends(get_db),
    gh: GitHubService = Depends(get_github_service),
) -> dict:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    token, _source = resolve_token_for_active_profile(gh)
    if not token:
        raise HTTPException(status_code=401, detail="Connect a GitHub account in Settings to load pull requests.")
    repository = _repository_name(db, project)
    return {"repository": repository, "pull_requests": gh.list_pulls(token, repository, state)}


@router.post("/projects/{project_id}/github/pulls", status_code=201)
def create_project_pull(
    project_id: int,
    payload: PullRequestCreate,
    db: Session = Depends(get_db),
    gh: GitHubService = Depends(get_github_service),
) -> dict:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    mode = settings_store.get_setting(db, "operating_mode")
    policy.require_confirmation(mode, payload.confirm, always=True, action="Creating a pull request")
    token, _source = resolve_token_for_active_profile(gh)
    if not token:
        raise HTTPException(status_code=401, detail="Connect a GitHub account in Settings before creating a pull request.")
    repository = _repository_name(db, project)
    head = payload.head_branch.strip()
    base = payload.base_branch.strip()
    if not head or not base or head == base:
        raise HTTPException(status_code=400, detail="Choose different head and base branches.")
    result = gh.create_pull(token, repository, title=payload.title.strip(), body=payload.body.strip(), head=head, base=base, draft=payload.draft)
    audit.record(db, "github.pull.create", f"Created pull request #{result['number']} for {repository}", project_id=project.id, details={"repository": repository, "number": result["number"], "head": head, "base": base})
    return result


@router.get("/projects/{project_id}/github/pulls/{pull_number}")
def get_project_pull_details(
    project_id: int,
    pull_number: int,
    db: Session = Depends(get_db),
    gh: GitHubService = Depends(get_github_service),
) -> dict:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    token, _source = resolve_token_for_active_profile(gh)
    if not token:
        raise HTTPException(status_code=401, detail="Connect a GitHub account in Settings to load pull request checks.")
    repository = _repository_name(db, project)
    return gh.pull_details(token, repository, pull_number)


@router.post("/projects/{project_id}/github/publish")
def publish_project(
    project_id: int,
    payload: PublishRequest,
    db: Session = Depends(get_db),
    gh: GitHubService = Depends(get_github_service),
) -> dict:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    git_service = get_git(db)
    result = publish_to_github(
        db, project, git_service, gh,
        repo_name=payload.repo_name, visibility=payload.visibility, description=payload.description,
        confirm=payload.confirm, bypass=payload.bypass_security, reason=payload.bypass_reason,
    )
    result["project"] = serialize_project(db, project, detailed=True)
    return result
