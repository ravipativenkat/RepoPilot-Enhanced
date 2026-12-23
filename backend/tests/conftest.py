import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

CLIENT_HEADERS = {"X-RepoPilot-Client": "web"}


def _reset_caches() -> None:
    from app.core.config import reset_settings_cache
    from app.database.session import reset_engine
    from app.core import logging as repolog
    import app.services.projects  # noqa: F401

    reset_engine()
    reset_settings_cache()


@pytest.fixture()
def app_env(tmp_path, monkeypatch):
    data_dir = tmp_path / "repopilot-data"
    monkeypatch.setenv("REPOPILOT_DATA_DIR", str(data_dir))
    monkeypatch.delenv("REPOPILOT_API_TOKEN", raising=False)
    monkeypatch.delenv("REPOPILOT_GITHUB_TOKEN", raising=False)
    _reset_caches()
    from app.main import create_app
    from app.database.session import activate_profile, init_db

    init_db()
    activate_profile("1000000000")
    application = create_app()
    yield application
    application.dependency_overrides.clear()
    _reset_caches()


@pytest.fixture()
def client(app_env):
    from fastapi.testclient import TestClient

    with TestClient(app_env, base_url="http://127.0.0.1") as test_client:
        test_client.headers.update(CLIENT_HEADERS)
        yield test_client


@pytest.fixture()
def workspace(tmp_path):
    root = tmp_path / "workspace"
    project = root / "demo-service"
    (project / "app").mkdir(parents=True)
    (project / "tests").mkdir()
    (project / "app" / "__init__.py").write_text("", encoding="utf-8")
    (project / "app" / "main.py").write_text(
        "import os\nfrom fastapi import FastAPI\n\napp = FastAPI()\nDATABASE_URL = os.environ.get('DATABASE_URL')\n",
        encoding="utf-8",
    )
    (project / "tests" / "test_main.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
    (project / "requirements.txt").write_text("fastapi==0.115.0\npytest==8.0.0\n", encoding="utf-8")
    (project / ".env").write_text("DATABASE_URL=postgres://demo:localdev@localhost/demo\n", encoding="utf-8")
    (project / "__pycache__").mkdir()
    (project / "__pycache__" / "main.cpython-311.pyc").write_bytes(b"\x00\x01binary")
    return root, project


def register_project(client, root: Path, subpath: str = "demo-service", name: str | None = None) -> dict:
    response = client.post("/api/v1/directories", json={"path": str(root)})
    assert response.status_code == 200, response.text
    root_id = response.json()["id"]
    body = {"root_id": root_id, "subpath": subpath}
    if name:
        body["name"] = name
    response = client.post("/api/v1/projects", json=body)
    assert response.status_code == 201, response.text
    return response.json()
