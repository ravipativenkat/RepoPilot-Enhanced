"""Key/value application settings persisted in SQLite."""

import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Setting

DEFAULTS: dict[str, object] = {
    "default_branch": "main",
    "default_repository_visibility": "private",
    "git_executable": "git",
    "operating_mode": "semi_automatic",
    "monitoring_enabled": False,
}

OPERATING_MODES = ("manual", "semi_automatic", "automatic")
EDITABLE_KEYS = {
    "default_branch": str,
    "default_repository_visibility": str,
    "git_executable": str,
    "operating_mode": str,
    "monitoring_enabled": bool,
}


def get_setting(db: Session, key: str):
    row = db.execute(select(Setting).where(Setting.key == key)).scalar_one_or_none()
    if row is None:
        return DEFAULTS.get(key)
    return json.loads(row.value_json)


def all_settings(db: Session) -> dict:
    merged = dict(DEFAULTS)
    for row in db.execute(select(Setting)).scalars():
        merged[row.key] = json.loads(row.value_json)
    return merged


def set_setting(db: Session, key: str, value) -> None:
    if key not in EDITABLE_KEYS:
        raise KeyError(f"Unknown setting: {key}")
    if not isinstance(value, EDITABLE_KEYS[key]):
        raise TypeError(f"Setting {key} expects {EDITABLE_KEYS[key].__name__}")
    row = db.execute(select(Setting).where(Setting.key == key)).scalar_one_or_none()
    encoded = json.dumps(value)
    if row is None:
        db.add(Setting(key=key, value_json=encoded))
    else:
        row.value_json = encoded
    db.commit()
