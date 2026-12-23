"""GitHub integration through the GitHub REST API (and the gh CLI when installed).

Tokens are never written to the repository or database. They are read from
``REPOPILOT_GITHUB_TOKEN`` or from the existing ``gh auth`` login.
"""

import os
import re
import shutil
import subprocess
import threading

import httpx

from app.core.redaction import redact_text
from app.core.profile import active_profile_id, set_active_profile

API_URL = "https://api.github.com"
_NAME_INVALID = re.compile(r"[^A-Za-z0-9._-]+")
_SESSION_TOKEN: str | None = None
_SESSION_TOKEN_LOCK = threading.Lock()


def parse_github_remote(remote: str | None) -> str | None:
    """Return owner/name from HTTPS or SSH GitHub remote URLs only."""
    value = (remote or "").strip()
    if not value:
        return None
    patterns = (
        r"^https?://github\.com/([^/]+)/([^/]+?)(?:\.git)?/?$",
        r"^git@github\.com:([^/]+)/([^/]+?)(?:\.git)?$",
        r"^ssh://git@github\.com/([^/]+)/([^/]+?)(?:\.git)?/?$",
    )
    for pattern in patterns:
        match = re.fullmatch(pattern, value, flags=re.IGNORECASE)
        if match:
            owner, name = match.groups()
            if owner and name and owner not in (".", "..") and name not in (".", ".."):
                return f"{owner}/{name}"
    return None


class GitHubError(Exception):
    def __init__(self, message: str, status_code: int = 400, code: str = "github_error"):
        super().__init__(redact_text(message))
        self.status_code = status_code
        self.code = code


def sanitize_repo_name(raw: str) -> str:
    name = _NAME_INVALID.sub("-", (raw or "").strip()).strip(".-")
    name = re.sub(r"-{2,}", "-", name)[:100]
    if not name:
        raise GitHubError("Repository name is empty or invalid after sanitizing.")
    return name


class GitHubService:
    def __init__(self, client: httpx.Client | None = None):
        self._client = client

    def cli_path(self) -> str | None:
        return shutil.which("gh")

    def cli_version(self) -> str | None:
        gh = self.cli_path()
        if not gh:
            return None
        try:
            proc = subprocess.run([gh, "--version"], capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            return None
        return proc.stdout.splitlines()[0].strip() if proc.returncode == 0 and proc.stdout else None

    def resolve_token(self) -> tuple[str | None, str | None]:
        with _SESSION_TOKEN_LOCK:
            if _SESSION_TOKEN:
                return _SESSION_TOKEN, "session"
        env_token = os.environ.get("REPOPILOT_GITHUB_TOKEN")
        if env_token:
            return env_token.strip(), "environment"
        gh = self.cli_path()
        if gh:
            try:
                proc = subprocess.run([gh, "auth", "token"], capture_output=True, text=True, timeout=15)
                if proc.returncode == 0 and proc.stdout.strip():
                    return proc.stdout.strip(), "gh-cli"
            except (OSError, subprocess.TimeoutExpired):
                pass
        return None, None

    def resolve_profile_token(self) -> tuple[str | None, str | None]:
        """Return a GitHub credential only when it belongs to the active local profile."""
        token, source = self.resolve_token()
        account_id = active_profile_id()
        if not token or account_id is None:
            return None, None
        response = self._request(token, "GET", "/user")
        if response.status_code != 200:
            set_active_profile(None)
            raise GitHubError("The GitHub credential for this profile is no longer valid. Sign in again.", status_code=401, code="github_auth_expired")
        current_account_id = str((response.json() or {}).get("id") or "")
        if current_account_id != account_id:
            set_active_profile(None)
            raise GitHubError(
                "The available GitHub credential belongs to a different account than the signed-in RepoPilot profile. "
                "Sign out, then sign in with the matching GitHub account.",
                status_code=403,
                code="github_profile_mismatch",
            )
        return token, source

    def connect_token(self, token: str) -> dict:
        """Verify a token and retain it in memory only for this backend session."""
        token = token.strip()
        response = self._request(token, "GET", "/user")
        if response.status_code != 200:
            raise GitHubError("GitHub rejected this token. Check that it is valid and has the required repository permissions.", status_code=401, code="github_auth")
        data = response.json()
        account_id = data.get("id")
        if account_id is not None and active_profile_id() != str(account_id):
            set_active_profile(None)
        global _SESSION_TOKEN
        with _SESSION_TOKEN_LOCK:
            _SESSION_TOKEN = token
        return {
            "cli_available": bool(self.cli_version()),
            "cli_version": self.cli_version(),
            "authenticated": True,
            "token_source": "session",
            "account": data.get("login"),
            "account_id": str(account_id) if account_id is not None else None,
            "profile_active": account_id is not None and active_profile_id() == str(account_id),
            "message": f"Connected as {data.get('login')}. This token is held in memory until RepoPilot closes.",
        }

    @staticmethod
    def disconnect_session() -> None:
        global _SESSION_TOKEN
        with _SESSION_TOKEN_LOCK:
            _SESSION_TOKEN = None

    def start_cli_login(self) -> dict:
        gh = self.cli_path()
        if not gh:
            raise GitHubError("GitHub CLI is not installed. Install GitHub CLI, or use the token option below.", status_code=409, code="github_cli_missing")
        command = [gh, "auth", "login", "--hostname", "github.com", "--git-protocol", "https", "--web", "--scopes", "repo"]
        try:
            if os.name == "nt":
                subprocess.Popen(command, creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0x00000010), close_fds=True)
            else:
                subprocess.Popen(command, start_new_session=True, close_fds=True)
        except OSError as exc:
            raise GitHubError(f"Could not start GitHub CLI sign-in: {exc}", status_code=500, code="github_cli_start_failed") from exc
        return {"started": True, "message": "Complete the GitHub device sign-in in the terminal/browser window, then refresh connection status."}

    def _get_client(self, token: str) -> httpx.Client:
        if self._client is not None:
            return self._client
        return httpx.Client(
            base_url=API_URL,
            timeout=30,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {token}",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "RepoPilot",
            },
        )

    def _request(self, token: str, method: str, url: str, **kwargs) -> httpx.Response:
        client = self._get_client(token)
        headers = {"Accept": "application/vnd.github+json", "Authorization": f"Bearer {token}"}
        headers.update(kwargs.pop("headers", {}))
        try:
            return client.request(method, url, headers=headers, **kwargs)
        except httpx.HTTPError as exc:
            raise GitHubError(f"Could not reach GitHub: {exc}", status_code=502, code="github_unreachable") from exc

    def status(self) -> dict:
        cli_version = self.cli_version()
        token, source = self.resolve_token()
        info = {
            "cli_available": bool(cli_version),
            "cli_version": cli_version,
            "authenticated": False,
            "token_source": source,
            "account": None,
            "account_id": None,
            "profile_active": False,
            "message": None,
        }
        if not token:
            set_active_profile(None)
            info["message"] = (
                "No GitHub token found. Install and sign in with the GitHub CLI (gh auth login) "
                "or set REPOPILOT_GITHUB_TOKEN in backend/.env."
            )
            return info
        response = self._request(token, "GET", "/user")
        if response.status_code == 200:
            data = response.json()
            info["authenticated"] = True
            info["account"] = data.get("login")
            info["account_id"] = str(data.get("id")) if data.get("id") is not None else None
            info["profile_active"] = info["account_id"] is not None and active_profile_id() == info["account_id"]
            if not info["profile_active"]:
                set_active_profile(None)
            info["message"] = f"Connected as {data.get('login')}."
        else:
            set_active_profile(None)
            info["message"] = f"GitHub rejected the token (HTTP {response.status_code})."
        return info

    def create_repo(self, token: str, name: str, private: bool, description: str = "") -> dict:
        response = self._request(
            token, "POST", "/user/repos",
            json={"name": name, "private": private, "description": description, "auto_init": False},
        )
        if response.status_code == 201:
            data = response.json()
            return {
                "full_name": data.get("full_name"),
                "html_url": data.get("html_url"),
                "clone_url": data.get("clone_url"),
                "default_branch": data.get("default_branch") or "main",
                "visibility": data.get("visibility") or ("private" if private else "public"),
            }
        message = ""
        try:
            message = (response.json() or {}).get("message") or ""
        except ValueError:
            message = response.text[:200]
        if response.status_code == 422 and "already exists" in message.lower():
            raise GitHubError(f"A repository named '{name}' already exists on your account.", status_code=409, code="repo_exists")
        if response.status_code == 401:
            raise GitHubError(
                "GitHub rejected the connected credential while creating the repository. It may have expired "
                "or been revoked. Reconnect GitHub in Settings, then try again.",
                status_code=401,
                code="github_auth_expired",
            )
        if response.status_code == 403:
            raise GitHubError(
                "GitHub accepted the sign-in but blocked repository creation. For a fine-grained token, "
                "grant Repository creation: Read and write (Administration: Read and write also works, "
                "but is broader). Contents: Read and write is needed for pushing the code. "
                "For GitHub CLI sign-in, authorize the CLI with the repo scope. If this is an organization, "
                "an organization owner may also need to approve the token. Then reconnect and retry. "
                f"GitHub said: {message or 'not authorized'}",
                status_code=403,
                code="github_missing_permissions",
            )
        raise GitHubError(f"GitHub could not create the repository: {message or response.status_code}", status_code=400)

    def list_pulls(self, token: str, full_name: str, state: str = "open") -> list[dict]:
        response = self._request(token, "GET", f"/repos/{full_name}/pulls", params={"state": state, "per_page": 50, "sort": "updated", "direction": "desc"})
        if response.status_code == 200:
            return [
                {
                    "number": item.get("number"),
                    "title": item.get("title"),
                    "body": item.get("body") or "",
                    "state": item.get("state"),
                    "draft": bool(item.get("draft")),
                    "html_url": item.get("html_url"),
                    "created_at": item.get("created_at"),
                    "updated_at": item.get("updated_at"),
                    "head_branch": (item.get("head") or {}).get("ref"),
                    "head_sha": (item.get("head") or {}).get("sha"),
                    "head_user": ((item.get("head") or {}).get("user") or {}).get("login"),
                    "base_branch": (item.get("base") or {}).get("ref"),
                    "mergeable": item.get("mergeable"),
                }
                for item in response.json()
            ]
        raise GitHubError(f"GitHub could not list pull requests for {full_name} (HTTP {response.status_code}).", status_code=400, code="github_pull_list_failed")

    def create_pull(self, token: str, full_name: str, *, title: str, body: str, head: str, base: str, draft: bool = False) -> dict:
        response = self._request(
            token,
            "POST",
            f"/repos/{full_name}/pulls",
            json={"title": title, "body": body, "head": head, "base": base, "draft": draft},
        )
        if response.status_code == 201:
            data = response.json()
            return {"number": data.get("number"), "title": data.get("title"), "state": data.get("state"), "draft": bool(data.get("draft")), "html_url": data.get("html_url"), "head_branch": (data.get("head") or {}).get("ref"), "base_branch": (data.get("base") or {}).get("ref")}
        try:
            message = (response.json() or {}).get("message") or ""
        except ValueError:
            message = ""
        if response.status_code in (401, 403):
            raise GitHubError(
                "GitHub blocked pull request creation. For a fine-grained token, grant Pull requests: "
                "Read and write for this repository. The token must also have access to the repository. "
                f"GitHub said: {message or 'not authorized'}",
                status_code=403,
                code="github_pull_permissions",
            )
        raise GitHubError(f"GitHub could not create the pull request: {message or response.status_code}", status_code=400, code="github_pull_create_failed")

    def pull_details(self, token: str, full_name: str, number: int) -> dict:
        response = self._request(token, "GET", f"/repos/{full_name}/pulls/{number}")
        if response.status_code != 200:
            raise GitHubError(f"GitHub could not load pull request #{number} (HTTP {response.status_code}).", status_code=400, code="github_pull_detail_failed")
        pull = response.json()
        sha = ((pull.get("head") or {}).get("sha") or "").strip()
        checks: list[dict] = []
        checks_status = "not_available"
        if sha:
            check_response = self._request(token, "GET", f"/repos/{full_name}/commits/{sha}/check-runs", params={"per_page": 50})
            if check_response.status_code == 200:
                checks = [
                    {"name": item.get("name"), "status": item.get("status"), "conclusion": item.get("conclusion"), "html_url": item.get("html_url")}
                    for item in (check_response.json().get("check_runs") or [])
                ]
                if not checks:
                    checks_status = "no_checks"
                elif any(item["status"] != "completed" for item in checks):
                    checks_status = "pending"
                elif any(item["conclusion"] not in ("success", "neutral", "skipped") for item in checks):
                    checks_status = "failed"
                else:
                    checks_status = "success"
        reviews_response = self._request(token, "GET", f"/repos/{full_name}/pulls/{number}/reviews", params={"per_page": 30})
        reviews = []
        if reviews_response.status_code == 200:
            reviews = [
                {"user": (item.get("user") or {}).get("login"), "state": item.get("state"), "submitted_at": item.get("submitted_at"), "html_url": item.get("html_url")}
                for item in reviews_response.json()
            ]
        comments_response = self._request(token, "GET", f"/repos/{full_name}/pulls/{number}/comments", params={"per_page": 30, "sort": "updated", "direction": "desc"})
        comments = []
        if comments_response.status_code == 200:
            comments = [
                {"user": (item.get("user") or {}).get("login"), "body": item.get("body") or "", "path": item.get("path"), "line": item.get("line") or item.get("original_line"), "html_url": item.get("html_url"), "created_at": item.get("created_at")}
                for item in comments_response.json()
            ]
        return {
            "number": number,
            "mergeable": pull.get("mergeable"),
            "mergeable_state": pull.get("mergeable_state"),
            "checks_status": checks_status,
            "checks": checks,
            "reviews": reviews,
            "comments": comments,
        }


def resolve_token_for_active_profile(gh: GitHubService) -> tuple[str | None, str | None]:
    """Resolve the profile-checked method, retaining compatibility with service adapters."""
    resolver = getattr(gh, "resolve_profile_token", None)
    if callable(resolver):
        return resolver()
    return gh.resolve_token()
