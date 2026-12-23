import httpx
import pytest

from app.github.service import API_URL, GitHubError, GitHubService, sanitize_repo_name


def _service_with(handler, monkeypatch):
    service = GitHubService(client=httpx.Client(base_url=API_URL, transport=httpx.MockTransport(handler)))
    monkeypatch.setattr(service, "resolve_token", lambda: ("fake-token", "test"))
    monkeypatch.setattr(service, "cli_version", lambda: None)
    return service


def test_status_reports_connected_account(monkeypatch):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers.get("authorization")
        return httpx.Response(200, json={"login": "octo-dev"})

    service = _service_with(handler, monkeypatch)
    status = service.status()
    assert status["authenticated"] is True
    assert status["account"] == "octo-dev"
    assert seen["auth"] == "Bearer fake-token"


def test_status_without_token_explains_how_to_connect(monkeypatch):
    service = GitHubService()
    monkeypatch.setattr(service, "resolve_token", lambda: (None, None))
    monkeypatch.setattr(service, "cli_version", lambda: None)
    status = service.status()
    assert status["authenticated"] is False
    assert "gh auth login" in status["message"]


def test_create_repo_maps_response(monkeypatch):
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["method"] = request.method
        captured["path"] = request.url.path
        import json

        captured["body"] = json.loads(request.content)
        return httpx.Response(201, json={
            "full_name": "octo-dev/new-app",
            "html_url": "https://github.com/octo-dev/new-app",
            "clone_url": "https://github.com/octo-dev/new-app.git",
            "default_branch": "main",
            "visibility": "private",
        })

    service = _service_with(handler, monkeypatch)
    repo = service.create_repo("fake-token", "new-app", True, "desc")
    assert captured == {"method": "POST", "path": "/user/repos",
                        "body": {"name": "new-app", "private": True, "description": "desc", "auto_init": False}}
    assert repo["full_name"] == "octo-dev/new-app"
    assert repo["clone_url"].endswith(".git")


def test_create_repo_error_mapping(monkeypatch):
    service = _service_with(lambda request: httpx.Response(422, json={"message": "Repository creation failed: name already exists on this account"}), monkeypatch)
    with pytest.raises(GitHubError) as exc:
        service.create_repo("t", "dup", True)
    assert exc.value.code == "repo_exists" and exc.value.status_code == 409

    denied = _service_with(lambda request: httpx.Response(401, json={"message": "Bad credentials"}), monkeypatch)
    with pytest.raises(GitHubError) as exc:
        denied.create_repo("t", "x", True)
    assert exc.value.code == "github_auth"

    unreachable = _service_with(lambda request: (_ for _ in ()).throw(httpx.ConnectError("no route")), monkeypatch)
    with pytest.raises(GitHubError) as exc:
        unreachable.status()
    assert exc.value.code == "github_unreachable"


def test_sanitize_repo_name():
    assert sanitize_repo_name("  My Repo!! 2024 ") == "My-Repo-2024"
    assert sanitize_repo_name("a---b") == "a-b"
    with pytest.raises(GitHubError):
        sanitize_repo_name("...")
