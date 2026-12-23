"""Bounded, read-only directory scan used by the detection engine."""

import os
from dataclasses import dataclass, field
from pathlib import Path

EXCLUDED_DIRS = {
    ".git", ".hg", ".svn", "node_modules", ".venv", "venv", "env", "__pycache__",
    ".pytest_cache", ".ruff_cache", ".mypy_cache", ".next", ".nuxt", ".svelte-kit",
    "dist", "build", "out", "target", "vendor", ".gradle", ".idea", "coverage",
    "htmlcov", ".dart_tool", ".tox", "site-packages", ".turbo", "bin", "obj",
}

KNOWN_MANIFESTS = {
    "package.json", "pyproject.toml", "requirements.txt", "requirements-dev.txt",
    "Pipfile", "setup.py", "setup.cfg", "go.mod", "Cargo.toml", "pom.xml",
    "build.gradle", "build.gradle.kts", "composer.json", "pubspec.yaml",
    "tsconfig.json", "Dockerfile", "docker-compose.yml", "Makefile",
}
KNOWN_MANIFEST_SUFFIXES = (".csproj", ".sln", ".fsproj")
LOCKFILES = {
    "package-lock.json": "npm", "pnpm-lock.yaml": "pnpm", "yarn.lock": "yarn",
    "bun.lockb": "bun", "bun.lock": "bun", "uv.lock": "uv", "poetry.lock": "Poetry",
    "pdm.lock": "PDM", "Pipfile.lock": "Pipenv", "Cargo.lock": "Cargo",
    "go.sum": "Go modules", "composer.lock": "Composer", "pubspec.lock": "pub",
}

MAX_DEPTH = 4
MAX_NOTABLE = 6000


@dataclass
class TreeScan:
    file_count: int = 0
    dir_count: int = 0
    total_size: int = 0
    ext_counts: dict[str, int] = field(default_factory=dict)
    top_level: list[dict] = field(default_factory=list)
    manifests: list[str] = field(default_factory=list)
    lockfiles: list[str] = field(default_factory=list)
    notable_paths: list[str] = field(default_factory=list)
    truncated: bool = False


def scan_tree(root: Path, max_files: int = 20_000) -> TreeScan:
    result = TreeScan()
    root = root.resolve()
    for entry in sorted(os.scandir(root), key=lambda e: e.name.lower()):
        if entry.name == ".git":
            continue
        try:
            is_dir = entry.is_dir(follow_symlinks=False)
            is_file = entry.is_file(follow_symlinks=False)
        except OSError:
            continue
        result.top_level.append({"name": entry.name, "type": "dir" if is_dir else "file"})

    stack: list[tuple[Path, int]] = [(root, 0)]
    while stack:
        current, depth = stack.pop()
        try:
            entries = list(os.scandir(current))
        except OSError:
            continue
        for entry in entries:
            if entry.name == ".git":
                continue
            try:
                if entry.is_symlink():
                    continue
                if entry.is_dir(follow_symlinks=False):
                    if entry.name in EXCLUDED_DIRS:
                        continue
                    result.dir_count += 1
                    rel = (Path(entry.path).relative_to(root)).as_posix()
                    if len(result.notable_paths) < MAX_NOTABLE:
                        result.notable_paths.append(rel + "/")
                    if depth + 1 < MAX_DEPTH:
                        stack.append((Path(entry.path), depth + 1))
                    continue
                if not entry.is_file(follow_symlinks=False):
                    continue
            except OSError:
                continue

            result.file_count += 1
            if result.file_count > max_files:
                result.truncated = True
                break
            try:
                result.total_size += entry.stat(follow_symlinks=False).st_size
            except OSError:
                pass
            rel = Path(entry.path).relative_to(root).as_posix()
            if len(result.notable_paths) < MAX_NOTABLE:
                result.notable_paths.append(rel)
            suffix = Path(entry.name).suffix.lower().lstrip(".")
            if suffix:
                result.ext_counts[suffix] = result.ext_counts.get(suffix, 0) + 1
            if depth <= 2:
                if entry.name in KNOWN_MANIFESTS or entry.name.endswith(KNOWN_MANIFEST_SUFFIXES):
                    result.manifests.append(rel)
                if entry.name in LOCKFILES:
                    result.lockfiles.append(rel)
        if result.truncated:
            break
    return result
