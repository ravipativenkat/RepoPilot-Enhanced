import json

from conftest import register_project

AWS_KEY = "AKIA" + "IOSFODNN7EXAMPLE"


def test_full_phase1_flow(client, workspace):
    root, project_dir = workspace
    project = register_project(client, root)
    pid = project["id"]

    # --- detection snapshot ---
    detection = project["detection"]
    assert detection["primary_language"] == "Python"
    names = {f["name"] for f in detection["frameworks"]}
    assert "FastAPI" in names and "pytest" in names
    assert detection["dependency_managers"] == ["pip"]
    assert detection["tests"]["has_tests"] is True
    issue_codes = {i["code"] for i in detection["config_issues"]}
    assert {"git_not_initialized", "readme_missing", "gitignore_missing", "env_file_present"} <= issue_codes
    assert detection["env_vars"] == ["DATABASE_URL"]
    assert isinstance(project["readiness_score"], int)
    assert project["completeness"]["score"] == project["readiness_score"]
    assert project["security"]["status"] == "not_scanned"

    listing = client.get("/api/v1/projects").json()
    assert listing["total"] == 1
    assert client.get("/api/v1/projects", params={"search": "nomatch"}).json()["total"] == 0

    # --- user overrides ---
    response = client.patch(f"/api/v1/projects/{pid}", json={"overrides": {"frameworks": ["FastAPI", "Custom Lib"], "notes": "checked by hand"}})
    assert response.status_code == 200
    assert [f["name"] for f in response.json()["detection"]["frameworks"]] == ["FastAPI", "Custom Lib"]
    response = client.patch(f"/api/v1/projects/{pid}", json={"overrides": {}})
    assert "Custom Lib" not in [f["name"] for f in response.json()["detection"]["frameworks"]]

    # --- recommendations ---
    recs = client.get(f"/api/v1/projects/{pid}/recommendations").json()
    rec_ids = [r["id"] for r in recs["recommendations"]]
    assert {"init_git", "add_gitignore", "add_readme", "env_example"} <= set(rec_ids)

    # --- preview/apply: .gitignore ---
    preview = client.post(f"/api/v1/projects/{pid}/plans", json={"kind": "gitignore"}).json()
    entry = preview["files"][0]
    assert entry["path"] == ".gitignore" and entry["action"] == "create"
    assert "__pycache__/" in entry["content"] and ".env" in entry["content"].splitlines()
    assert not (project_dir / ".gitignore").exists(), "preview must not write files"

    applied = client.post(f"/api/v1/plans/{preview['id']}/apply", json={})
    assert applied.status_code == 200, applied.text
    assert applied.json()["results"][0]["result"] == "created"
    assert (project_dir / ".gitignore").is_file()

    again = client.post(f"/api/v1/projects/{pid}/plans", json={"kind": "gitignore"}).json()
    assert again["files"][0]["action"] == "unchanged"
    result = client.post(f"/api/v1/plans/{again['id']}/apply", json={}).json()["results"][0]
    assert result["result"] == "skipped"
    # a plan can only be applied once
    assert client.post(f"/api/v1/plans/{again['id']}/apply", json={}).status_code == 409

    # --- README: no silent overwrite ---
    first_readme = client.post(f"/api/v1/projects/{pid}/plans", json={"kind": "readme", "options": {"description": "Demo API"}}).json()
    assert first_readme["files"][0]["action"] == "create"
    assert "Demo API" in first_readme["files"][0]["content"]
    client.post(f"/api/v1/plans/{first_readme['id']}/apply", json={})
    readme_path = project_dir / "README.md"
    assert "Demo API" in readme_path.read_text(encoding="utf-8")
    readme_path.write_text("old hand written readme\n", encoding="utf-8")

    no_overwrite = client.post(f"/api/v1/projects/{pid}/plans", json={"kind": "readme"}).json()
    assert no_overwrite["files"][0]["action"] == "update"
    assert no_overwrite["files"][0]["approved"] is False
    assert "-old hand written readme" in no_overwrite["files"][0]["diff"]
    skipped = client.post(f"/api/v1/plans/{no_overwrite['id']}/apply", json={}).json()["results"][0]
    assert skipped["result"] == "skipped"
    assert readme_path.read_text(encoding="utf-8") == "old hand written readme\n"

    with_overwrite = client.post(
        f"/api/v1/projects/{pid}/plans", json={"kind": "readme", "options": {"overwrite_files": ["README.md"]}}
    ).json()
    assert with_overwrite["files"][0]["approved"] is True
    # stale plan protection: file changes after preview
    readme_path.write_text("changed after preview\n", encoding="utf-8")
    stale = client.post(f"/api/v1/plans/{with_overwrite['id']}/apply", json={})
    assert stale.status_code == 409
    assert stale.json()["code"] == "plan_error"

    fresh = client.post(
        f"/api/v1/projects/{pid}/plans", json={"kind": "readme", "options": {"overwrite_files": ["README.md"]}}
    ).json()
    assert client.post(f"/api/v1/plans/{fresh['id']}/apply", json={}).json()["results"][0]["result"] == "overwritten"
    assert "# demo-service" in readme_path.read_text(encoding="utf-8")

    bundle = client.post(f"/api/v1/projects/{pid}/plans", json={"kind": "bundle", "options": {"author": "Demo Dev", "license": "MIT"}}).json()
    actions = {f["path"]: f["action"] for f in bundle["files"]}
    assert actions[".gitignore"] == "unchanged"
    assert actions["CONTRIBUTING.md"] == "create"
    assert actions["LICENSE"] == "create"
    assert actions[".env.example"] == "create"
    applied_bundle = client.post(f"/api/v1/plans/{bundle['id']}/apply", json={}).json()
    assert {r["path"]: r["result"] for r in applied_bundle["results"]}[".gitignore"] == "skipped"
    assert (project_dir / "LICENSE").is_file()
    env_example = (project_dir / ".env.example").read_text(encoding="utf-8")
    assert "DATABASE_URL=" in env_example and "localdev" not in env_example

    # --- git init / user config / commit ---
    init = client.post(f"/api/v1/projects/{pid}/git/init", json={})
    assert init.status_code == 200, init.text
    assert init.json()["branch"] == "main" and init.json()["user_configured"] is False
    assert client.post(f"/api/v1/projects/{pid}/git/init", json={}).status_code == 409

    blocked_user = client.post(f"/api/v1/projects/{pid}/git/commit", json={"message": "initial commit"})
    assert blocked_user.status_code == 409 and blocked_user.json()["code"] == "git_user_missing"

    configured = client.post(f"/api/v1/projects/{pid}/git/user", json={"name": "Demo Dev", "email": "demo@example.com"})
    assert configured.status_code == 200 and configured.json()["configured"] is True

    initial = client.post(f"/api/v1/projects/{pid}/git/commit", json={"message": "Initial commit"})
    assert initial.status_code == 200, initial.text
    initial_sha = initial.json()["sha"]
    assert initial.json()["files_committed"] >= 5
    assert initial.json()["security"]["bypassed"] is False

    # --- security gate blocks a commit with a secret ---
    secret_file = project_dir / "app" / "secrets_demo.py"
    secret_file.write_text(f'AWS_KEY = "{AWS_KEY}"\n', encoding="utf-8")
    blocked = client.post(f"/api/v1/projects/{pid}/git/commit", json={"message": "add config"})
    assert blocked.status_code == 409, blocked.text
    body = blocked.json()
    assert body["code"] == "security_blocked"
    assert body["findings"], "expected findings in blocked response"
    dumped = json.dumps(body)
    assert AWS_KEY not in dumped, "raw secret must never appear in API responses"
    assert "***" in body["findings"][0]["masked_excerpt"]
    assert body["findings"][0]["guidance"]["rotate_steps"]
    blocked_activity = client.get("/api/v1/activity", params={"status": "blocked"}).json()
    assert blocked_activity["total"] >= 1
    assert "Commit blocked" in blocked_activity["entries"][0]["summary"]
    # HEAD unchanged after block
    assert client.get(f"/api/v1/projects/{pid}/git/commits").json()["commits"][0]["sha"] == initial_sha

    # audited bypass succeeds
    bypassed = client.post(
        f"/api/v1/projects/{pid}/git/commit",
        json={"message": "add demo config", "bypass_security": True, "bypass_reason": "synthetic test key, will be rotated"},
    )
    assert bypassed.status_code == 200, bypassed.text
    assert bypassed.json()["security"]["bypassed"] is True
    assert bypassed.json()["security"]["findings_count"] >= 1

    (project_dir / "app" / "notes.py").write_text("print('hello')\n", encoding="utf-8")
    normal = client.post(f"/api/v1/projects/{pid}/git/commit", json={"message": "Add notes"})
    assert normal.status_code == 200 and normal.json()["security"]["bypassed"] is False
    assert normal.json()["sha"] != bypassed.json()["sha"]

    # --- git status ---
    status = client.get(f"/api/v1/projects/{pid}/git/status").json()
    assert status["is_repo"] is True and status["branch"] == "main"
    assert status["staged"] == [] and status["unstaged"] == [] and status["untracked"] == []
    assert status["user"]["configured"] is True
    assert len(status["recent_commits"]) == 3

    nothing = client.post(f"/api/v1/projects/{pid}/git/commit", json={"message": "no changes"})
    assert nothing.status_code == 400 and nothing.json()["code"] == "nothing_staged"

    push_without_remote = client.post(f"/api/v1/projects/{pid}/git/push", json={})
    assert push_without_remote.status_code == 409 and push_without_remote.json()["code"] == "no_remote"

    # --- Security Center ---
    scan = client.post(f"/api/v1/projects/{pid}/security/scan", json={"scope": "files"})
    assert scan.status_code == 200, scan.text
    scan_body = scan.json()
    assert scan_body["tool"] == "builtin"
    kinds = {(f["file_path"], f["rule_id"]) for f in scan_body["findings"]}
    assert ("app/secrets_demo.py", "SEC-AWS-KEY") in kinds
    assert (".env", "SEC-ENV-FILE") in kinds
    assert AWS_KEY not in json.dumps(scan_body)
    assert scan_body["severity_counts"]["critical"] >= 1

    history = client.post(f"/api/v1/projects/{pid}/security/scan", json={"scope": "history"}).json()
    assert any(f["commit_sha"] == bypassed.json()["sha"] for f in history["findings"])

    staged_scan = client.post(f"/api/v1/projects/{pid}/security/scan", json={"scope": "staged"}).json()
    assert staged_scan["findings_count"] == 0

    overview = client.get(f"/api/v1/projects/{pid}/security/overview").json()
    assert overview["summary"]["status"] == "action_required"
    assert overview["watchlist"]["tracked_sensitive"] == []
    assert ".env" in overview["suggested_gitignore"]
    scans = client.get(f"/api/v1/projects/{pid}/security/scans").json()["scans"]
    assert len(scans) >= 4
    detail = client.get(f"/api/v1/projects/{pid}/security/scans/{overview['latest_scan']['id']}").json()
    assert "findings" in detail

    # --- dashboard ---
    dashboard = client.get("/api/v1/dashboard").json()
    assert dashboard["total_projects"] == 1
    assert dashboard["projects_requiring_attention"] == 1
    assert dashboard["security_warnings"]["critical"] >= 1
    assert dashboard["connected_repositories"] == 0
    assert dashboard["open_tasks"] == 0 and dashboard["pending_pull_requests"] == 0

    # --- operating mode: manual requires confirmation ---
    settings = client.put("/api/v1/settings", json={"operating_mode": "manual", "default_branch": "main"})
    assert settings.status_code == 200 and settings.json()["values"]["operating_mode"] == "manual"
    manual = client.post(f"/api/v1/projects/{pid}/git/commit", json={"message": "x"})
    assert manual.status_code == 400 and manual.json()["code"] == "confirmation_required"
    manual_init = client.post(f"/api/v1/projects/{pid}/git/init", json={"confirm": True})
    assert manual_init.status_code == 409 and manual_init.json()["code"] == "already_repo"
    client.put("/api/v1/settings", json={"operating_mode": "semi_automatic"})
    assert client.put("/api/v1/settings", json={"operating_mode": "invalid"}).status_code == 422

    # --- system ---
    tools = client.get("/api/v1/system/tools").json()
    assert tools["git"]["installed"] is True
    backup = client.post("/api/v1/system/backup")
    assert backup.status_code == 200 and backup.json()["size_bytes"] > 0
    assert len(client.get("/api/v1/system/backups").json()["backups"]) == 1
    export = client.get("/api/v1/system/export").json()
    assert export["projects"][0]["id"] == pid and len(export["audit_logs"]) > 0
    logs = client.get("/api/v1/system/logs", params={"lines": 20}).json()
    assert isinstance(logs["lines"], list)
    assert client.get("/api/v1/activity", params={"action": "automation.apply"}).json()["total"] >= 2

    # --- removing a project never deletes files ---
    assert client.delete(f"/api/v1/projects/{pid}").json()["files_deleted"] is False
    assert project_dir.is_dir()
    assert client.delete(f"/api/v1/projects/{pid}").status_code == 404


def test_new_folder_and_root_removal(client, workspace):
    root, _project_dir = workspace
    root_resp = client.post("/api/v1/directories", json={"path": str(root)})
    root_id = root_resp.json()["id"]
    created = client.post("/api/v1/projects/new-folder", json={"root_id": root_id, "folder_name": "fresh-app"})
    assert created.status_code == 201, created.text
    assert created.json()["detection"]["project_types"] == ["Unknown / Empty"]
    assert (root / "fresh-app").is_dir()
    duplicate = client.post("/api/v1/projects/new-folder", json={"root_id": root_id, "folder_name": "fresh-app"})
    assert duplicate.status_code == 409
    bad_name = client.post("/api/v1/projects/new-folder", json={"root_id": root_id, "folder_name": "../escape"})
    assert bad_name.status_code == 422
    assert client.delete(f"/api/v1/directories/{root_id}").status_code == 409
    pid = created.json()["id"]
    client.delete(f"/api/v1/projects/{pid}")
    removed = client.delete(f"/api/v1/directories/{root_id}")
    assert removed.status_code == 200 and removed.json()["removed"] is True
    assert (root / "fresh-app").is_dir()
