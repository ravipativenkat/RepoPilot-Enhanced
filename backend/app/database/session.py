"""Engine and session management for the local SQLite database."""

from collections.abc import Generator
import sqlite3
import threading
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.profile import active_profile_id, set_active_profile
from app.database.models import Base

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None
_profile_engines: dict[str, Engine] = {}
_profile_factories: dict[str, sessionmaker[Session]] = {}
_profile_lock = threading.RLock()


def _enable_foreign_keys(dbapi_connection, _record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        settings = get_settings()
        _engine = create_engine(
            settings.database_url,
            connect_args={"check_same_thread": False, "timeout": 15},
            future=True,
        )
        event.listen(_engine, "connect", _enable_foreign_keys)
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)
    return _session_factory


def init_db() -> None:
    Base.metadata.create_all(bind=get_engine())


def reset_engine() -> None:
    """Dispose the engine so the next call re-reads settings (used by tests)."""
    global _engine, _session_factory, _profile_engines, _profile_factories
    if _engine is not None:
        _engine.dispose()
    for engine in _profile_engines.values():
        engine.dispose()
    _engine = None
    _session_factory = None
    _profile_engines = {}
    _profile_factories = {}
    set_active_profile(None)


def _profile_path(account_id: str) -> Path:
    return get_settings().data_dir / "profiles" / f"github-{account_id}.db"


def _copy_legacy_database_once(target: Path) -> None:
    """Let the first local GitHub profile claim the existing single-user DB."""
    settings = get_settings()
    legacy = settings.data_dir / "repopilot.db"
    profile_dir = target.parent
    profile_dir.mkdir(parents=True, exist_ok=True)
    existing_profiles = tuple(profile_dir.glob("github-*.db"))
    if target.exists() or existing_profiles or not legacy.exists():
        return
    source = sqlite3.connect(str(legacy))
    destination = sqlite3.connect(str(target))
    try:
        source.backup(destination)
    finally:
        source.close()
        destination.close()


def get_profile_database_path(account_id: str | None = None) -> Path:
    key = account_id or active_profile_id()
    if key is None:
        raise HTTPException(status_code=401, detail="Sign in to a GitHub profile to access its local workspace.")
    if not key.isdigit() or len(key) > 20:
        raise HTTPException(status_code=400, detail="GitHub account ID is not valid for a local profile.")
    target = _profile_path(key)
    with _profile_lock:
        _copy_legacy_database_once(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        if key not in _profile_engines:
            profile_engine = create_engine(
                f"sqlite:///{target.as_posix()}",
                connect_args={"check_same_thread": False, "timeout": 15},
                future=True,
            )
            event.listen(profile_engine, "connect", _enable_foreign_keys)
            Base.metadata.create_all(bind=profile_engine)
            _profile_engines[key] = profile_engine
            _profile_factories[key] = sessionmaker(bind=profile_engine, autoflush=False, expire_on_commit=False)
    return target


def activate_profile(account_id: str | int) -> None:
    key = str(account_id)
    get_profile_database_path(key)
    set_active_profile(key)


def get_db() -> Generator[Session, None, None]:
    key = active_profile_id()
    if key is None:
        raise HTTPException(status_code=401, detail="Sign in to a GitHub profile to access its local workspace.")
    get_profile_database_path(key)
    session = _profile_factories[key]()
    try:
        yield session
    finally:
        session.close()
