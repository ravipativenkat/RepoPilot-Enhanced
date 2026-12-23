"""Pydantic request models for the RepoPilot REST API."""

from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator


class RootCreate(BaseModel):
    path: str = Field(min_length=1, max_length=2000)
    label: str = Field(default="", max_length=120)


class ProjectCreate(BaseModel):
    root_id: int
    subpath: str = Field(default="", max_length=1000)
    name: str | None = Field(default=None, max_length=200)
    description: str = Field(default="", max_length=2000)


class NewFolderCreate(BaseModel):
    root_id: int
    folder_name: str = Field(min_length=1, max_length=100)
    name: str | None = Field(default=None, max_length=200)
    description: str = Field(default="", max_length=2000)

    @field_validator("folder_name")
    @classmethod
    def valid_folder_name(cls, value: str) -> str:
        value = value.strip()
        if not value or value in (".", "..") or any(ch in value for ch in '/\\:*?"<>|') or value != value.strip(" ."):
            raise ValueError("Folder name contains characters that are not allowed.")
        return value


class Overrides(BaseModel):
    primary_language: str | None = Field(default=None, max_length=60)
    frameworks: list[str] | None = Field(default=None, max_length=50)
    dependency_managers: list[str] | None = Field(default=None, max_length=20)
    notes: str | None = Field(default=None, max_length=1000)


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    overrides: Overrides | None = None


class PlanCreate(BaseModel):
    kind: Literal["gitignore", "readme", "contributing", "license", "env_example", "bundle"]
    options: dict = Field(default_factory=dict)


class PlanApply(BaseModel):
    confirm: bool = False


class GitInitRequest(BaseModel):
    default_branch: str | None = Field(default=None, max_length=100)
    confirm: bool = False


class GitUserRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=254)


class CommitRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    include_all: bool = True
    bypass_security: bool = False
    bypass_reason: str | None = Field(default=None, max_length=500)
    confirm: bool = False


class PushRequest(BaseModel):
    remote: str = Field(default="origin", max_length=100)
    branch: str | None = Field(default=None, max_length=100)
    bypass_security: bool = False
    bypass_reason: str | None = Field(default=None, max_length=500)
    confirm: bool = False


class ScanRequest(BaseModel):
    scope: Literal["files", "staged", "history"] = "files"
    use_gitleaks: bool = True


class IntegrationReviewRequest(BaseModel):
    base_branch: str = Field(min_length=1, max_length=100)
    contributor_branch: str = Field(min_length=1, max_length=100)


class GitBranchRequest(BaseModel):
    action: Literal["create", "switch"]
    name: str = Field(min_length=1, max_length=200)
    confirm: bool = False


class GitFetchRequest(BaseModel):
    remote: str = Field(default="origin", min_length=1, max_length=100)
    confirm: bool = False


class GitHubTokenConnectRequest(BaseModel):
    token: str = Field(min_length=20, max_length=500)


class PullRequestCreate(BaseModel):
    title: str = Field(min_length=1, max_length=256)
    body: str = Field(default="", max_length=65536)
    head_branch: str = Field(min_length=1, max_length=200)
    base_branch: str = Field(min_length=1, max_length=200)
    draft: bool = False
    confirm: bool = False


TeamRole = Literal["owner", "maintainer", "developer", "reviewer", "viewer"]


class TeamMemberCreate(BaseModel):
    display_name: str = Field(min_length=1, max_length=120)
    github_username: str | None = Field(default=None, max_length=39)
    email: str | None = Field(default=None, max_length=254)
    role: TeamRole = "developer"


class TeamMemberUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    github_username: str | None = Field(default=None, max_length=39)
    email: str | None = Field(default=None, max_length=254)
    role: TeamRole | None = None


TaskStatus = Literal["backlog", "todo", "in_progress", "review", "done"]
TaskPriority = Literal["low", "medium", "high", "urgent"]


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=180)
    description: str = Field(default="", max_length=5000)
    status: TaskStatus = "backlog"
    priority: TaskPriority = "medium"
    project_id: int | None = None
    assignee_id: int | None = None
    branch_name: str | None = Field(default=None, max_length=200)
    pull_request_url: str | None = Field(default=None, max_length=500)
    commit_sha: str | None = Field(default=None, max_length=40)
    due_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")

    @field_validator("pull_request_url")
    @classmethod
    def valid_pull_request_url(cls, value: str | None) -> str | None:
        return _validate_pull_request_url(value)

    @field_validator("commit_sha")
    @classmethod
    def valid_commit_sha(cls, value: str | None) -> str | None:
        if value and not all(char in "0123456789abcdefABCDEF" for char in value):
            raise ValueError("Commit SHA must contain hexadecimal characters only.")
        return value


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=180)
    description: str | None = Field(default=None, max_length=5000)
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    project_id: int | None = None
    assignee_id: int | None = None
    branch_name: str | None = Field(default=None, max_length=200)
    pull_request_url: str | None = Field(default=None, max_length=500)
    commit_sha: str | None = Field(default=None, max_length=40)
    due_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")

    @field_validator("pull_request_url")
    @classmethod
    def valid_pull_request_url(cls, value: str | None) -> str | None:
        return _validate_pull_request_url(value)

    @field_validator("commit_sha")
    @classmethod
    def valid_commit_sha(cls, value: str | None) -> str | None:
        if value and not all(char in "0123456789abcdefABCDEF" for char in value):
            raise ValueError("Commit SHA must contain hexadecimal characters only.")
        return value


def _validate_pull_request_url(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    parsed = urlparse(value.strip())
    if parsed.scheme != "https" or parsed.hostname not in {"github.com", "www.github.com"}:
        raise ValueError("Pull request link must be an HTTPS GitHub URL.")
    if not parsed.path.strip("/"):
        raise ValueError("Enter a link to a GitHub pull request.")
    return value.strip()


class ReportSnapshotCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    project_id: int | None = None
    period_days: int = Field(ge=1, le=365)
    report: dict


class PublishRequest(BaseModel):
    repo_name: str = Field(min_length=1, max_length=100)
    visibility: Literal["private", "public"] = "private"
    description: str = Field(default="", max_length=350)
    confirm: bool = False
    bypass_security: bool = False
    bypass_reason: str | None = Field(default=None, max_length=500)


class SettingsUpdate(BaseModel):
    default_branch: str | None = Field(default=None, max_length=100)
    default_repository_visibility: Literal["private", "public"] | None = None
    git_executable: str | None = Field(default=None, max_length=500)
    operating_mode: Literal["manual", "semi_automatic", "automatic"] | None = None
    monitoring_enabled: bool | None = None
