"""Active local RepoPilot profile state.

The desktop app has one active local profile at a time. GitHub account IDs are
used only as stable local profile keys; public multi-user sessions are not
implemented by this module.
"""

import re
import threading

_PROFILE_ID_PATTERN = re.compile(r"^[0-9]{1,20}$")
_active_profile_id: str | None = None
_lock = threading.RLock()


def active_profile_id() -> str | None:
    with _lock:
        return _active_profile_id


def set_active_profile(account_id: str | int | None) -> None:
    global _active_profile_id
    value = str(account_id) if account_id is not None else None
    if value is not None and not _PROFILE_ID_PATTERN.fullmatch(value):
        raise ValueError("GitHub account ID is not valid for a local profile.")
    with _lock:
        _active_profile_id = value
