"""Thin, non-interactive wrapper around the Git CLI."""

import base64
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit


class GitError(RuntimeError):
    def __init__(self, message: str, returncode: int = 1, stderr: str = ""):
        super().__init__(message)
        self.returncode = returncode
        self.stderr = stderr


@dataclass
class GitResult:
    returncode: int
    stdout: str
    stderr: str


class GitService:
    def __init__(self, executable: str = "git", timeout: int = 120):
        self.executable = executable or "git"
        self.timeout = timeout

    def _env(self) -> dict[str, str]:
        env = os.environ.copy()
        env.update(
            {
                "GIT_TERMINAL_PROMPT": "0",
                "LC_ALL": "C",
                "GIT_PAGER": "cat",
                "GIT_OPTIONAL_LOCKS": "0",
            }
        )
        return env

    def run(
        self,
        args: list[str],
        cwd: Path,
        check: bool = True,
        input_text: str | None = None,
        extra_env: dict[str, str] | None = None,
    ) -> GitResult:
        env = self._env()
        if extra_env:
            env.update(extra_env)
        try:
            proc = subprocess.run(
                [self.executable, *args],
                cwd=str(cwd),
                env=env,
                input=input_text,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout,
            )
        except FileNotFoundError as exc:
            raise GitError(f"Git executable not found: {self.executable}") from exc
        except subprocess.TimeoutExpired as exc:
            raise GitError(f"Git command timed out after {self.timeout}s") from exc
        result = GitResult(proc.returncode, proc.stdout, proc.stderr)
        if check and proc.returncode != 0:
            message = (proc.stderr or proc.stdout).strip() or f"git {' '.join(args)} failed"
            raise GitError(message, proc.returncode, proc.stderr)
        return result

    def version(self) -> str | None:
        try:
            out = self.run(["--version"], Path.cwd(), check=False)
        except GitError:
            return None
        return out.stdout.strip() if out.returncode == 0 else None

    def is_available(self) -> bool:
        return self.version() is not None

    def is_repo(self, path: Path) -> bool:
        if not (path / ".git").exists():
            return False
        res = self.run(["rev-parse", "--is-inside-work-tree"], path, check=False)
        return res.returncode == 0 and res.stdout.strip() == "true"

    def init(self, path: Path, default_branch: str = "main") -> None:
        self.run(["init", "-b", default_branch], path)

    def current_branch(self, path: Path) -> str | None:
        res = self.run(["symbolic-ref", "--short", "-q", "HEAD"], path, check=False)
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
        res = self.run(["rev-parse", "--abbrev-ref", "HEAD"], path, check=False)
        return res.stdout.strip() if res.returncode == 0 else None

    def has_commits(self, path: Path) -> bool:
        res = self.run(["rev-parse", "--verify", "-q", "HEAD"], path, check=False)
        return res.returncode == 0

    def status_porcelain(self, path: Path) -> list[tuple[str, str]]:
        """Return (status_code, file_path) pairs from ``git status --porcelain``."""
        res = self.run(["status", "--porcelain=v1", "-z"], path, check=False)
        if res.returncode != 0:
            return []
        entries: list[tuple[str, str]] = []
        parts = res.stdout.split("\0")
        i = 0
        while i < len(parts):
            item = parts[i]
            i += 1
            if len(item) < 4:
                continue
            code, file_path = item[:2], item[3:]
            entries.append((code, file_path))
            if code[0] in ("R", "C") and i < len(parts):
                i += 1
        return entries

    def config_get(self, path: Path, key: str) -> str | None:
        res = self.run(["config", "--get", key], path, check=False)
        value = res.stdout.strip()
        return value or None

    def config_set_local(self, path: Path, key: str, value: str) -> None:
        self.run(["config", "--local", key, value], path)

    def check_user_config(self, path: Path) -> dict:
        name = self.config_get(path, "user.name") if self.is_repo(path) else None
        email = self.config_get(path, "user.email") if self.is_repo(path) else None
        return {"name": name, "email": email, "configured": bool(name and email)}

    def add_all(self, path: Path) -> None:
        self.run(["add", "-A"], path)

    def add_paths(self, path: Path, files: list[str]) -> None:
        self.run(["add", "--", *files], path)

    def staged_files(self, path: Path) -> list[str]:
        res = self.run(["diff", "--cached", "--name-only", "-z"], path, check=False)
        if res.returncode != 0:
            return []
        return [p for p in res.stdout.split("\0") if p]

    def unstaged_files(self, path: Path) -> list[str]:
        res = self.run(["diff", "--name-only", "-z"], path, check=False)
        if res.returncode != 0:
            return []
        return [p for p in res.stdout.split("\0") if p]

    def untracked_files(self, path: Path) -> list[str]:
        res = self.run(["ls-files", "--others", "--exclude-standard", "-z"], path, check=False)
        if res.returncode != 0:
            return []
        return [p for p in res.stdout.split("\0") if p]

    def tracked_files(self, path: Path) -> list[str]:
        res = self.run(["ls-files", "-z"], path, check=False)
        if res.returncode != 0:
            return []
        return [p for p in res.stdout.split("\0") if p]

    def diff_cached(self, path: Path, file_path: str | None = None) -> str:
        args = ["diff", "--cached", "--no-color", "--unified=0"]
        if file_path:
            args += ["--", file_path]
        return self.run(args, path, check=False).stdout

    def show_file_staged(self, path: Path, file_path: str) -> str | None:
        res = self.run(["show", f":{file_path}"], path, check=False)
        return res.stdout if res.returncode == 0 else None

    def commit(self, path: Path, message: str) -> str:
        self.run(["commit", "-m", message], path)
        return self.run(["rev-parse", "HEAD"], path).stdout.strip()

    def remotes(self, path: Path) -> list[dict]:
        res = self.run(["remote", "-v"], path, check=False)
        if res.returncode != 0:
            return []
        seen: dict[str, dict] = {}
        for line in res.stdout.splitlines():
            parts = line.split()
            if len(parts) >= 2:
                name, url = parts[0], parts[1]
                seen.setdefault(name, {"name": name, "url": url})
        return list(seen.values())

    def remote_url(self, path: Path, name: str = "origin") -> str | None:
        res = self.run(["remote", "get-url", name], path, check=False)
        value = res.stdout.strip()
        return value or None

    def add_remote(self, path: Path, name: str, url: str) -> None:
        self.run(["remote", "add", name, url], path)

    def set_remote(self, path: Path, name: str, url: str) -> None:
        self.run(["remote", "set-url", name, url], path)

    def upstream(self, path: Path, branch: str) -> str | None:
        res = self.run(["rev-parse", "--abbrev-ref", "--symbolic-full-name", f"{branch}@{{upstream}}"], path, check=False)
        return res.stdout.strip() if res.returncode == 0 else None

    def commits_ahead(self, path: Path, upstream: str | None, limit: int = 200) -> list[str]:
        if upstream:
            res = self.run(["rev-list", f"--max-count={limit}", f"{upstream}..HEAD"], path, check=False)
        else:
            res = self.run(["rev-list", f"--max-count={limit}", "HEAD"], path, check=False)
        if res.returncode != 0:
            return []
        return [line.strip() for line in res.stdout.splitlines() if line.strip()]

    def push(self, path: Path, remote: str, branch: str, set_upstream: bool = True, token: str | None = None) -> str:
        args = ["push"]
        if set_upstream:
            args.append("--set-upstream")
        args += [remote, branch]
        extra_env: dict[str, str] = {}
        remote_url = self.remote_url(path, remote) or ""
        parsed = urlsplit(remote_url)
        if token and parsed.scheme.lower() == "https" and (parsed.hostname or "").lower() == "github.com":
            # Keep the token out of Git's command line and repository config. Git reads
            # this one-command config from the child process environment only.
            credential = base64.b64encode(f"x-access-token:{token}".encode("utf-8")).decode("ascii")
            extra_env = {
                "GIT_CONFIG_COUNT": "2",
                "GIT_CONFIG_KEY_0": "http.https://github.com/.extraheader",
                "GIT_CONFIG_VALUE_0": "",
                "GIT_CONFIG_KEY_1": "http.https://github.com/.extraheader",
                "GIT_CONFIG_VALUE_1": f"AUTHORIZATION: basic {credential}",
            }
        res = self.run(args, path, extra_env=extra_env)
        return (res.stdout + res.stderr).strip()

    def log(self, path: Path, limit: int = 20) -> list[dict]:
        res = self.run(
            ["log", f"--max-count={limit}", "--pretty=format:%H%x1f%an%x1f%ae%x1f%aI%x1f%s"],
            path,
            check=False,
        )
        if res.returncode != 0:
            return []
        commits = []
        for line in res.stdout.splitlines():
            parts = line.split("\x1f")
            if len(parts) == 5:
                commits.append(
                    {"sha": parts[0], "author": parts[1], "email": parts[2], "date": parts[3], "subject": parts[4]}
                )
        return commits

    def commit_files(self, path: Path, sha: str) -> list[str]:
        res = self.run(
            ["diff-tree", "--no-commit-id", "--name-only", "-r", "--root", "-z", sha], path, check=False
        )
        if res.returncode != 0:
            return []
        return [p for p in res.stdout.split("\0") if p]

    def show_patch(self, path: Path, sha: str) -> str:
        res = self.run(["show", "--no-color", "--unified=0", "--format=", sha], path, check=False)
        return res.stdout if res.returncode == 0 else ""
