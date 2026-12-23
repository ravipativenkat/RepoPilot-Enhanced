import os

import pytest
from fastapi.testclient import TestClient

CLIENT = {"X-RepoPilot-Client": "web"}


@pytest.fixture()
def raw_client(app_env):
    with TestClient(app_env, base_url="http://127.0.0.1") as test_client:
        yield test_client


def test_foreign_host_header_is_rejected(raw_client):
    response = raw_client.get("/api/v1/health", headers={"host": "evil.example.com"})
    assert response.status_code == 403
    assert "local" in response.json()["detail"].lower()
    assert raw_client.get("/api/v1/health").status_code == 200


def test_mutations_require_client_header(raw_client, tmp_path):
    (tmp_path / "ws").mkdir()
    body = {"path": str(tmp_path / "ws")}
    assert raw_client.post("/api/v1/directories", json=body).status_code == 403
    wrong = raw_client.post("/api/v1/directories", json=body, headers={"X-RepoPilot-Client": "other"})
    assert wrong.status_code == 403
    ok = raw_client.post("/api/v1/directories", json=body, headers=CLIENT)
    assert ok.status_code == 200


def test_origin_is_checked_and_allowed_origin_gets_cors_header(raw_client, tmp_path):
    (tmp_path / "ws").mkdir()
    body = {"path": str(tmp_path / "ws")}
    evil = raw_client.post("/api/v1/directories", json=body, headers={**CLIENT, "Origin": "https://evil.example.com"})
    assert evil.status_code == 403
    allowed = raw_client.post("/api/v1/directories", json=body, headers={**CLIENT, "Origin": "http://localhost:5173"})
    assert allowed.status_code == 200
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert "set-cookie" not in allowed.headers


def test_cors_preflight_is_answered(raw_client):
    preflight = raw_client.options(
        "/api/v1/projects",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-repopilot-client",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_api_token_env_is_enforced(tmp_path, monkeypatch):
    from app.core.config import reset_settings_cache
    from app.database import session as db_session
    from app.database.session import init_db
    from app.main import create_app

    monkeypatch.setenv("REPOPILOT_DATA_DIR", str(tmp_path / "data-token"))
    monkeypatch.setenv("REPOPILOT_API_TOKEN", "local-test-token-value")
    db_session.reset_engine()
    reset_settings_cache()
    try:
        init_db()
        application = create_app()
        with TestClient(application, base_url="http://127.0.0.1") as test_client:
            assert test_client.get("/api/v1/health").status_code == 401
            denied = test_client.get("/api/v1/health", headers={"X-API-Token": "wrong"})
            assert denied.status_code == 401
            ok = test_client.get("/api/v1/health", headers={"X-API-Token": "local-test-token-value"})
            assert ok.status_code == 200
    finally:
        db_session.reset_engine()
        reset_settings_cache()


def test_workspace_paths_are_confined(raw_client, tmp_path):
    root = tmp_path / "ws"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    base = {"path": str(root)}
    root_id = raw_client.post("/api/v1/directories", json=base, headers=CLIENT).json()["id"]

    assert raw_client.post("/api/v1/directories", json={"path": "relative/folder"}, headers=CLIENT).status_code == 400
    assert raw_client.post("/api/v1/directories", json={"path": str(tmp_path / "missing")}, headers=CLIENT).status_code == 400

    escape = raw_client.post("/api/v1/projects", json={"root_id": root_id, "subpath": "../outside"}, headers=CLIENT)
    assert escape.status_code in (400, 403), escape.text

    if hasattr(os, "symlink"):
        link = root / "link-out"
        try:
            link.symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            link = None
        if link is not None:
            via_link = raw_client.post("/api/v1/projects", json={"root_id": root_id, "subpath": "link-out"}, headers=CLIENT)
            assert via_link.status_code in (400, 403), via_link.text


def test_folder_picker_endpoint_handles_unavailable_dialog(raw_client, tmp_path, monkeypatch):
    from app.api import directories as directories_api

    monkeypatch.setattr(directories_api, "pick_folder", lambda: {"picked": False, "path": None, "available": False, "message": "not available"})
    unavailable = raw_client.post("/api/v1/directories/pick", headers=CLIENT)
    assert unavailable.status_code == 200
    assert unavailable.json()["picked"] is False and unavailable.json()["available"] is False

    picked_dir = tmp_path / "picked"
    picked_dir.mkdir()
    monkeypatch.setattr(directories_api, "pick_folder", lambda: {"picked": True, "path": str(picked_dir), "available": True, "message": "ok"})
    picked = raw_client.post("/api/v1/directories/pick", headers=CLIENT)
    assert picked.status_code == 200
    assert picked.json()["picked"] is True
    assert picked.json()["directory"]["path"] == str(picked_dir.resolve())


def test_path_helper_rejects_escape(tmp_path):
    from app.core.paths import PathNotAllowed, ensure_within_roots, normalize_dir

    root = tmp_path / "root"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    assert ensure_within_roots(root / "child", [root]).name == "child"
    with pytest.raises(PathNotAllowed):
        ensure_within_roots(outside, [root])
    with pytest.raises(PathNotAllowed):
        ensure_within_roots(root / ".." / "outside", [root])
    with pytest.raises(ValueError):
        normalize_dir(str(tmp_path / "nope"))
