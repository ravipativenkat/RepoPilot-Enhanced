"""Path safety helpers: every project operation must stay inside an approved root."""

import os
from pathlib import Path


class PathNotAllowed(PermissionError):
    """Raised when a path is outside every approved workspace root."""


def normalize_dir(raw: str) -> Path:
    candidate = Path(os.path.expanduser(raw.strip().strip('"')))
    if not candidate.is_absolute():
        raise ValueError("Path must be absolute.")
    resolved = candidate.resolve()
    if not resolved.is_dir():
        raise ValueError(f"Directory does not exist: {resolved}")
    return resolved


def is_within(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def ensure_within_roots(path: Path, roots: list[Path]) -> Path:
    resolved = path.resolve()
    for root in roots:
        if is_within(resolved, root):
            return resolved
    raise PathNotAllowed("Path is outside every approved workspace folder. Add its folder in Settings first.")
