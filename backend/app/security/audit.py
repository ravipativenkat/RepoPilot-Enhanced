"""Static security review helpers for common project risks.

The audit deliberately separates concrete code signals from controls that need a
human or a framework-aware scanner. A clean result is not a security guarantee.
"""

import os
import re
from datetime import datetime, timezone
from pathlib import Path

from app.detectors.scan import EXCLUDED_DIRS
from app.security.scanner import Finding, ScanOutcome, scan_directory
from app.security.rules import is_sensitive_path
from app.repository.git import GitService
from app.core.redaction import redact_text

MAX_AUDIT_FILES = 20_000
MAX_AUDIT_FILE_BYTES = 1_000_000

_PATTERNS: tuple[tuple[str, str, str, re.Pattern[str], str], ...] = (
    (
        "AUDIT-DEBUG", "Debug mode", "high",
        re.compile(r"(?i)(?:debug\s*=\s*true|DEBUG\s*=\s*true|FastAPI\s*\([^)]*debug\s*=\s*true)"),
        "Disable debug mode in production. Debug output can disclose internals and request data.",
    ),
    (
        "AUDIT-HTML-INJECTION", "Unsafe HTML rendering", "high",
        re.compile(r"dangerouslySetInnerHTML|\.innerHTML\s*=|document\.write\s*\("),
        "Review the data source and sanitize untrusted HTML before rendering it.",
    ),
    (
        "AUDIT-EVAL", "Dynamic code execution", "high",
        re.compile(r"\beval\s*\(|\bexec\s*\(|\bnew\s+Function\s*\("),
        "Remove dynamic code execution where possible; validate any unavoidable input at the boundary.",
    ),
    (
        "AUDIT-WILDCARD-CORS", "Wildcard CORS", "medium",
        re.compile(r"(?:allow_origins\s*=\s*\[\s*['\"]\*|Access-Control-Allow-Origin\s*[:=]\s*['\"]\*)"),
        "Restrict cross-origin access to the specific browser origins that need it.",
    ),
    (
        "AUDIT-PLAINTEXT-SQL", "Interpolated SQL", "high",
        re.compile(r"(?:execute|executemany)\s*\(\s*f['\"]|(?:SELECT|INSERT|UPDATE|DELETE)[^\n]*\.format\s*\(", re.I),
        "Use parameterized queries instead of concatenating user-controlled values into SQL.",
    ),
)


def _read_text(path: Path) -> str | None:
    try:
        if path.stat().st_size > MAX_AUDIT_FILE_BYTES:
            return None
        raw = path.read_bytes()
        if b"\x00" in raw[:1024]:
            return None
        return raw.decode("utf-8", errors="replace")
    except OSError:
        return None


def _source_files(root: Path) -> list[tuple[str, Path]]:
    files: list[tuple[str, Path]] = []
    for current, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = [name for name in dirs if name not in EXCLUDED_DIRS and not (Path(current) / name).is_symlink()]
        for name in names:
            path = Path(current) / name
            if path.is_symlink() or path.suffix.lower() not in {
                ".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".html", ".sql", ".php", ".java", ".go", ".rb", ".cs", ".env"
            }:
                continue
            rel = path.relative_to(root).as_posix()
            files.append((rel, path))
            if len(files) >= MAX_AUDIT_FILES:
                return files
    return files


def _manual_check(check_id: str, title: str, severity: str, explanation: str) -> dict:
    return {
        "id": check_id, "title": title, "severity": severity, "status": "manual_review",
        "summary": explanation, "findings": [],
    }


def audit_project(root: Path, git: GitService, secret_scan: ScanOutcome) -> dict:
    """Create a project security report with findings and explicit review limits."""
    root = root.resolve()
    sources = _source_files(root)
    static_findings: list[Finding] = []
    seen: set[tuple[str, int, str]] = set()
    text_cache: dict[str, str] = {}
    signals: set[str] = set()

    for rel, path in sources:
        content = _read_text(path)
        if content is None:
            continue
        text_cache[rel] = content
        if re.search(r"(?i)\b(?:auth|authentication|authorize|authorization|current_user|permission|role_check)\b", content):
            signals.add("auth")
        if re.search(r"(?i)\b(?:rate.?limit|slowapi|limiter|throttle)\b", content):
            signals.add("rate_limit")
        if re.search(r"(?i)\b(?:content-security-policy|x-content-type-options|x-frame-options|securityheadersmiddleware)\b", content):
            signals.add("headers")
        if re.search(r"(?i)\b(?:bcrypt|argon2|scrypt|pbkdf2|passlib|passwordhash)\b", content):
            signals.add("password_hashing")
        for rule_id, title, severity, pattern, remediation in _PATTERNS:
            for line_no, line in enumerate(content.splitlines(), start=1):
                if "re.compile(" in line:
                    continue
                match = pattern.search(line)
                key = (rel, line_no, rule_id)
                if match and key not in seen:
                    seen.add(key)
                    excerpt = line.strip()
                    # Never return the raw matching value if it resembles a credential.
                    excerpt = re.sub(r"(?i)(token|secret|password|api[_-]?key)(\s*[:=]\s*)['\"]?[^\s,'\"]+", r"\1\2***", excerpt)
                    excerpt = redact_text(excerpt)
                    static_findings.append(Finding(
                        rule_id=rule_id, category=title, severity=severity, file_path=rel,
                        line=line_no, masked_excerpt=excerpt[:140],
                    ))

    secret_findings = list(secret_scan.findings)
    watch = {"tracked_sensitive": [], "untracked_sensitive": [], "ignored_ok": True}
    if git.is_repo(root):
        try:
            tracked = git.tracked_files(root)
            untracked = git.untracked_files(root)
            watch["tracked_sensitive"] = [p for p in tracked if is_sensitive_path(p)]
            watch["untracked_sensitive"] = [p for p in untracked if is_sensitive_path(p)]
            watch["ignored_ok"] = not watch["tracked_sensitive"]
        except Exception:
            # Static audit should still return useful results if Git cannot read status.
            watch = {"tracked_sensitive": [], "untracked_sensitive": [], "ignored_ok": False}

    findings_by_rule: dict[str, list[Finding]] = {}
    for finding in [*secret_findings, *static_findings]:
        findings_by_rule.setdefault(finding.rule_id, []).append(finding)

    checks: list[dict] = []
    for rule_id, title, severity, _pattern, remediation in _PATTERNS:
        matches = findings_by_rule.get(rule_id, [])
        checks.append({
            "id": rule_id, "title": title, "severity": severity,
            "status": "finding" if matches else "passed",
            "summary": remediation if matches else "No matching high-risk pattern was found in scanned source files.",
            "findings": [item.to_dict() for item in matches[:100]],
        })

    secret_matches = [item for item in secret_findings]
    checks.insert(0, {
        "id": "AUDIT-SECRETS", "title": "Secrets and sensitive files", "severity": "critical",
        "status": "finding" if secret_matches or watch["tracked_sensitive"] or watch["untracked_sensitive"] else "passed",
        "summary": f"Built-in scanner reviewed {secret_scan.files_scanned} file(s); rotate any exposed credentials before removing them.",
        "findings": [item.to_dict() for item in secret_matches[:100]],
        "tracked_sensitive": watch["tracked_sensitive"], "untracked_sensitive": watch["untracked_sensitive"],
    })

    manifest_names = {"package.json", "pyproject.toml", "requirements.txt", "Pipfile", "Cargo.toml", "go.mod", "composer.json", "pom.xml"}
    lock_names = {"package-lock.json", "pnpm-lock.yaml", "yarn.lock", "bun.lock", "uv.lock", "poetry.lock", "Pipfile.lock", "Cargo.lock", "go.sum", "composer.lock"}
    manifests: list[str] = []
    lockfiles: list[str] = []
    for current, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = [name for name in dirs if name not in EXCLUDED_DIRS and not (Path(current) / name).is_symlink()]
        for name in names:
            relative = (Path(current) / name).relative_to(root).as_posix()
            if name in manifest_names:
                manifests.append(relative)
            if name in lock_names:
                lockfiles.append(relative)
    checks.append({
        "id": "AUDIT-DEPENDENCIES", "title": "Dependency inventory", "severity": "medium",
        "status": "passed" if manifests and lockfiles else "manual_review",
        "summary": (
            f"Found {len(manifests)} manifest(s) and {len(lockfiles)} lockfile(s). Run the package manager's current vulnerability audit and review updates."
            if manifests else "No common dependency manifest was recognized; verify the project's dependency inventory manually."
        ), "findings": [], "manifests": manifests, "lockfiles": lockfiles,
    })

    manual = [
        ("AUDIT-AUTH", "Authentication and access control", "high", "Static text cannot prove that every route authenticates users or enforces ownership and role checks."),
        ("AUDIT-RATE-LIMIT", "Rate limiting and abuse controls", "medium", "Verify limits cover login, password reset, expensive operations and public APIs."),
        ("AUDIT-HEADERS", "Security headers and transport", "medium", "Verify production HTTPS, CSP, frame protection, content type and referrer policies at the deployed edge."),
        ("AUDIT-PASSWORDS", "Password storage", "critical", "Confirm passwords use a current adaptive hash such as Argon2id, scrypt or bcrypt with safe parameters."),
        ("AUDIT-DATABASE", "Database access and authorization", "high", "Review least-privilege database credentials, parameterized queries, tenant scoping, backups and encryption requirements."),
        ("AUDIT-ADMIN", "Admin routes and sensitive operations", "high", "List administrative routes and verify least privilege, audit logging, CSRF protection and safe error handling."),
        ("AUDIT-TIME", "Clock and certificate settings", "low", "Check UTC timestamps, synchronized system clocks, certificate validation and expiry monitoring in deployment."),
        ("AUDIT-INPUT", "Form and API input validation", "high", "Review each input boundary for schema validation, output encoding, upload limits and abuse cases."),
        ("AUDIT-EXTERNAL", "Dependency vulnerability database", "high", "No online package vulnerability database was queried by this local static review. Run npm audit, pip-audit, or the relevant ecosystem scanner."),
    ]
    for check_id, title, severity, explanation in manual:
        check = _manual_check(check_id, title, severity, explanation)
        if check_id == "AUDIT-AUTH" and "auth" in signals:
            check["summary"] += " Authentication-related symbols were seen, but coverage still needs review."
        if check_id == "AUDIT-RATE-LIMIT" and "rate_limit" in signals:
            check["summary"] += " Rate-limit-related symbols were seen, but coverage still needs review."
        if check_id == "AUDIT-HEADERS" and "headers" in signals:
            check["summary"] += " Header-related symbols were seen, but production behavior still needs review."
        if check_id == "AUDIT-PASSWORDS" and "password_hashing" in signals:
            check["summary"] += " A password-hashing symbol was seen; verify the actual algorithm and settings."
        checks.append(check)

    counts = {"finding": 0, "manual_review": 0, "passed": 0}
    for check in checks:
        counts[check["status"]] += 1
    return {
        "status": "action_required" if any(c["status"] == "finding" for c in checks) else "review_required" if counts["manual_review"] else "clear",
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "files_reviewed": len(text_cache),
        "checks": checks,
        "counts": counts,
        "limitations": [
            "Static pattern checks can miss vulnerabilities and can produce false positives.",
            "Authentication, authorization, runtime configuration and dependency advisories need framework-aware or human review.",
            "The audit does not change source code, install packages, run project code or publish to GitHub.",
        ],
    }


def scan_for_audit(root: Path, max_files: int = 20_000, max_bytes: int = 1_000_000) -> ScanOutcome:
    return scan_directory(root, max_files=max_files, max_bytes=max_bytes)
