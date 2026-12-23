import subprocess
from pathlib import Path

import pytest

from conftest import register_project

AWS_KEY = "AKIA" + "IOSFODNN7EXAMPLE"


def _git(cwd: Path | None, *args: str, git_dir: Path | None = None) -> str:
    cmd = ["git"]
    if git_dir is not None:
        cmd += ["--git-dir", str(git_dir)]
    cmd += list(args)
    proc = subprocess.run(cmd, cwd=str(cwd) if cwd else None, capture_output=True, text=True, check=True)
    return proc.stdout


class FakeGitHub:
    def __init__(self, remote_path: Path):
        self.remote_path = remote_path
        self.created: list[dict] = []

    def resolve_token(self):
        return "fake-token", "test"

    def status(self):
        return {"cli_available": False, "cli_version": None, "authenticated": True, "token_source": "test", "account": "demo-org", "message": "ok"}

    def create_repo(self, token, name, private, description=""):
        self.created.append({"token": token, "name": name, "private": private, "description": description})
        full = f"demo-org/{name}"
        return {
            "full_name": full,
            "html_url": f"https://github.com/{full}",
            "clone_url": str(self.remote_path),
            "default_branch": "main",
            "visibility": "private" if private else "public",
        }


@pytest.fixture()
def bare_remote(tmp_path):
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", "-b", "main", str(remote)], check=True, capture_output=True)
    return remote


@pytest.fixture()
def fake_github(app_env, bare_remote):
    from app.api import github as github_api

    fake = FakeGitHub(bare_remote)
    app_env.dependency_overrides[github_api.get_github_service] = lambda: fake
    return fake


def _prepare_repo(client, root: Path, subpath: str = "demo-service") -> tuple[int, Path]:
    project = register_project(client, root, subpath=subpath)
    pid = project["id"]
    path = Path(project["path"])
    plan = client.post(f"/api/v1/projects/{pid}/plans", json={"kind": "gitignore"}).json()
    assert client.post(f"/api/v1/plans/{plan['id']}/apply", json={}).status_code == 200
    assert client.post(f"/api/v1/projects/{pid}/git/init", json={}).status_code == 200
    assert client.post(f"/api/v1/projects/{pid}/git/user", json={"name": "Demo Dev", "email": "demo@example.com"}).status_code == 200
    return pid, path


def test_publish_requires_confirmation_and_pushes_to_remote(client, workspace, fake_github):
    root, _ = workspace
    pid, project_dir = _prepare_repo(client, root)
    commit = client.post(f"/api/v1/projects/{pid}/git/commit", json={"message": "Initial commit"})
    assert commit.status_code == 200, commit.text

    no_confirm = client.post(
        f"/api/v1/projects/{pid}/github/publish",
        json={"repo_name": "demo-service", "visibility": "private", "confirm": False},
    )
    assert no_confirm.status_code == 400
    assert no_confirm.json()["code"] == "confirmation_required"
    assert fake_github.created == []

    published = client.post(
        f"/api/v1/projects/{pid}/github/publish",
        json={"repo_name": "demo service!!", "visibility": "private", "description": "Demo", "confirm": True},
    )
    assert published.status_code == 200, published.text
    body = published.json()
    assert body["repository"]["full_name"] == "demo-org/demo-service"
    assert body["commits_pushed"] == 1
    assert body["branch"] == "main"
    assert fake_github.created == [{"token": "fake-token", "name": "demo-service", "private": True, "description": "Demo"}]
    assert body["project"]["github_full_name"] == "demo-org/demo-service"
    assert body["project"]["github_visibility"] == "private"

    remote_log = _git(None, "log", "--oneline", "main", git_dir=fake_github.remote_path)
    assert "Initial commit" in remote_log

    second_publish = client.post(
        f"/api/v1/projects/{pid}/github/publish",
        json={"repo_name": "another-name", "confirm": True},
    )
    assert second_publish.status_code == 409
    assert second_publish.json()["code"] == "remote_exists"

    # new commit then push
    (project_dir / "app" / "extra.py").write_text("VALUE = 1\n", encoding="utf-8")
    assert client.post(f"/api/v1/projects/{pid}/git/commit", json={"message": "Add extra module"}).status_code == 200
    pushed = client.post(f"/api/v1/projects/{pid}/git/push", json={})
    assert pushed.status_code == 200, pushed.text
    assert pushed.json()["commits_pushed"] == 1
    status = client.get(f"/api/v1/projects/{pid}/git/status").json()
    assert status["upstream"] == "origin/main"

    up_to_date = client.post(f"/api/v1/projects/{pid}/git/push", json={})
    assert up_to_date.status_code == 200 and up_to_date.json()["commits_pushed"] == 0

    activity = client.get("/api/v1/activity", params={"action": "github.publish"}).json()
    assert activity["total"] >= 1 and activity["entries"][0]["status"] == "success"


def test_push_scans_commits_made_outside_repopilot(client, workspace, fake_github):
    root, _ = workspace
    pid, project_dir = _prepare_repo(client, root)
    assert client.post(f"/api/v1/projects/{pid}/git/commit", json={"message": "Initial commit"}).status_code == 200
    assert client.post(f"/api/v1/projects/{pid}/github/publish", json={"repo_name": "demo-app", "confirm": True}).status_code == 200

    # secret added and committed directly with the git CLI, bypassing RepoPilot's commit gate
    (project_dir / "app" / "leak.py").write_text(f'AWS_KEY = "{AWS_KEY}"\n', encoding="utf-8")
    _git(project_dir, "add", "-A")
    _git(project_dir, "commit", "-m", "direct commit with secret")

    blocked = client.post(f"/api/v1/projects/{pid}/git/push", json={})
    assert blocked.status_code == 409, blocked.text
    assert blocked.json()["code"] == "security_blocked"
    assert AWS_KEY not in str(blocked.json())
    assert all(f["masked_excerpt"] for f in blocked.json()["findings"])
    remote_log = _git(None, "log", "--oneline", "main", git_dir=fake_github.remote_path)
    assert "direct commit with secret" not in remote_log

    bypass = client.post(
        f"/api/v1/projects/{pid}/git/push",
        json={"bypass_security": True, "bypass_reason": "synthetic key used only in tests", "confirm": True},
    )
    assert bypass.status_code == 200, bypass.text
    assert bypass.json()["commits_pushed"] == 1
    assert bypass.json()["security"]["bypassed"] is True
    assert "direct commit with secret" in _git(None, "log", "--oneline", "main", git_dir=fake_github.remote_path)


def test_publish_is_blocked_when_history_contains_secrets(client, workspace, fake_github):
    root, project_dir = workspace
    pid, path = _prepare_repo(client, root)
    (path / "app" / "leak.py").write_text(f'AWS_KEY = "{AWS_KEY}"\n', encoding="utf-8")
    _git(path, "add", "-A")
    _git(path, "commit", "-m", "secret commit")

    blocked = client.post(
        f"/api/v1/projects/{pid}/github/publish",
        json={"repo_name": "leaky-app", "confirm": True},
    )
    assert blocked.status_code == 409
    assert blocked.json()["code"] == "security_blocked"
    assert fake_github.created == [], "no GitHub repository may be created when the gate blocks"
    activity = client.get("/api/v1/activity", params={"action": "github.publish", "status": "blocked"}).json()
    assert activity["total"] == 1


def test_publish_rejects_public_or_unsafe_inputs_validation(client, workspace, fake_github):
    root, _ = workspace
    pid, _ = _prepare_repo(client, root)
    bad_visibility = client.post(
        f"/api/v1/projects/{pid}/github/publish",
        json={"repo_name": "x", "visibility": "internal", "confirm": True},
    )
    assert bad_visibility.status_code == 422
    no_commits = client.post(
        f"/api/v1/projects/{pid}/github/publish",
        json={"repo_name": "x", "confirm": True},
    )
    assert no_commits.status_code == 400 and no_commits.json()["code"] == "no_commits"
    assert fake_github.created == []
