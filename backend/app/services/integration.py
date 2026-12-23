"""Read-only branch integration previews for contributor branches."""

import posixpath
import re
from pathlib import PurePosixPath

from app.repository.git import GitError, GitService

_CONFLICT_PATH = re.compile(r"CONFLICT[^\n]*?(?: in |: )(.+)$", re.IGNORECASE)
_RELATIVE_IMPORT = re.compile(
    r"(?:\bfrom\s*|\bimport\s*\(|\brequire\s*\()\s*['\"](\.[^'\"]+)['\"]"
)
_PYTHON_RELATIVE_IMPORT = re.compile(r"^\s*from\s+(\.+)([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)?\s+import\b")
_SOURCE_EXTENSIONS = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".py"}
_RESOLVE_EXTENSIONS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".json")


def local_branches(path, git: GitService) -> dict:
    if not git.is_repo(path):
        return {"is_repo": False, "current_branch": None, "branches": []}
    result = git.run(["for-each-ref", "--format=%(refname:short)", "refs/heads"], path)
    branches = sorted({line.strip() for line in result.stdout.splitlines() if line.strip()})
    return {"is_repo": True, "current_branch": git.current_branch(path), "branches": branches}


def _missing_relative_imports(path, git: GitService, branch: str) -> list[dict]:
    listing = git.run(["ls-tree", "-r", "--name-only", branch], path).stdout
    files = {line.strip() for line in listing.splitlines() if line.strip()}
    findings: list[dict] = []
    for source in sorted(files):
        if PurePosixPath(source).suffix.lower() not in _SOURCE_EXTENSIONS:
            continue
        if len(findings) >= 100:
            break
        result = git.run(["show", f"{branch}:{source}"], path, check=False)
        if result.returncode != 0 or len(result.stdout) > 1_000_000:
            continue
        for line_no, line in enumerate(result.stdout.splitlines(), start=1):
            if PurePosixPath(source).suffix.lower() == ".py":
                py_match = _PYTHON_RELATIVE_IMPORT.search(line)
                if py_match:
                    level, module = len(py_match.group(1)), py_match.group(2) or ""
                    package_dir = PurePosixPath(source).parent
                    for _ in range(max(0, level - 1)):
                        package_dir = package_dir.parent
                    module_path = posixpath.normpath(str(package_dir.joinpath(*module.split(".")))) if module else str(package_dir)
                    if module_path != ".." and not module_path.startswith("../"):
                        options = {module_path + ".py", module_path.rstrip("/") + "/__init__.py"}
                        if not any(option in files for option in options):
                            findings.append({"file_path": source, "line": line_no, "reference": "." * level + module.replace(".", "/")})
                            if len(findings) >= 100:
                                break
                continue
            for match in _RELATIVE_IMPORT.finditer(line):
                requested = match.group(1)
                candidate = str(PurePosixPath(source).parent.joinpath(requested))
                normalized = posixpath.normpath(candidate)
                if normalized == ".." or normalized.startswith("../"):
                    continue
                options = {normalized}
                if not PurePosixPath(normalized).suffix:
                    options.update(normalized + ext for ext in _RESOLVE_EXTENSIONS)
                    options.update(normalized + "/index" + ext for ext in _RESOLVE_EXTENSIONS)
                if not any(option in files for option in options):
                    findings.append({"file_path": source, "line": line_no, "reference": requested})
                    if len(findings) >= 100:
                        break
    return findings


def review_integration(path, git: GitService, base: str, head: str) -> dict:
    """Preview merge risk without changing the index, worktree, or branch refs."""
    branches = local_branches(path, git)
    if not branches["is_repo"]:
        raise ValueError("Initialize Git before reviewing branches.")
    if base not in branches["branches"]:
        raise ValueError(f"Base branch '{base}' does not exist locally. Fetch it from GitHub or choose another branch.")
    if head not in branches["branches"]:
        raise ValueError(f"Contributor branch '{head}' does not exist locally. Fetch it from GitHub or choose another branch.")
    if base == head:
        raise ValueError("Choose two different branches to review.")

    base_ref, head_ref = f"refs/heads/{base}", f"refs/heads/{head}"
    merge_base_result = git.run(["merge-base", base_ref, head_ref], path, check=False)
    if merge_base_result.returncode != 0:
        raise ValueError("These branches have no common ancestor and cannot be reviewed as a normal merge.")
    merge_base = merge_base_result.stdout.strip()
    base_changed = {
        line.strip() for line in git.run(["diff", "--name-only", merge_base, base_ref, "--"], path).stdout.splitlines() if line.strip()
    }
    head_changed = {
        line.strip() for line in git.run(["diff", "--name-only", merge_base, head_ref, "--"], path).stdout.splitlines() if line.strip()
    }
    overlap = sorted(base_changed & head_changed)

    merge_result = git.run(["merge-tree", "--write-tree", base_ref, head_ref], path, check=False)
    merge_supported = merge_result.returncode in (0, 1)
    conflicts: set[str] = set()
    if merge_supported:
        conflict_line_seen = False
        for line in merge_result.stdout.splitlines() + merge_result.stderr.splitlines():
            if line.lstrip().startswith("CONFLICT"):
                conflict_line_seen = True
            match = _CONFLICT_PATH.search(line)
            if match:
                conflicts.add(match.group(1).strip().strip("'\""))
        if conflict_line_seen and not conflicts:
            conflicts.add("Git reported a conflict but did not provide a file path")
    elif merge_result.returncode != 0:
        raise GitError("Git could not create a merge preview: " + (merge_result.stderr or merge_result.stdout).strip())

    missing = _missing_relative_imports(path, git, head_ref)
    dirty_status = git.status_porcelain(path)
    dirty_files = sorted({file_path for _status, file_path in dirty_status})
    dirty = bool(dirty_files)
    status = "blocked" if conflicts or missing else "review_required" if overlap or dirty else "ready_for_human_review"
    return {
        "base_branch": base,
        "contributor_branch": head,
        "status": status,
        "merge_preview_available": merge_supported,
        "worktree_clean": not dirty,
        "dirty_files": dirty_files,
        "changed_files": {"base": sorted(base_changed), "contributor": sorted(head_changed)},
        "overlapping_files": overlap,
        "conflicts": sorted(conflicts),
        "missing_relative_imports": missing,
        "summary": (
            "Resolve the listed merge conflicts and missing relative imports before integration."
            if conflicts or missing else
            "Both branches changed the same files; review the combined behavior and tests before merging."
            if overlap else
            "No structural merge blockers were detected. Review the changes and run the project's checks before merging."
        ),
        "note": "This is a local, read-only merge preview. It does not merge, commit, push, or run contributor code.",
    }
