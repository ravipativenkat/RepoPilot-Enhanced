"""Secret scanner: built-in rule engine, Git patch scanning and optional Gitleaks."""

import json
import os
import re
import subprocess
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

from app.core.redaction import redact_text
from app.detectors.scan import EXCLUDED_DIRS
from app.repository.git import GitService
from app.security.rules import (
    SECRET_RULES,
    SEVERITY_ORDER,
    is_placeholder,
    is_sensitive_path,
    is_skipped_content_file,
    shannon_entropy,
)

MAX_LINE_SCAN = 4000
EXCERPT_LENGTH = 140


@dataclass
class Finding:
    rule_id: str
    category: str
    severity: str
    file_path: str
    line: int
    masked_excerpt: str
    commit_sha: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ScanOutcome:
    findings: list[Finding] = field(default_factory=list)
    files_scanned: int = 0
    skipped_files: int = 0
    binary_files: int = 0
    tool: str = "builtin"
    notes: list[str] = field(default_factory=list)


def _masked_excerpt(line: str, spans: list[tuple[int, int]]) -> str:
    """Build a short excerpt with every matched span replaced by a mask."""
    masked = line.strip()
    # Replace longer spans first so indexes stay valid.
    for start, end in sorted(spans, key=lambda s: -s[1]):
        masked = masked[:start] + "***" + masked[end:]
    masked = redact_text(masked)
    if len(masked) > EXCERPT_LENGTH:
        masked = masked[: EXCERPT_LENGTH - 3] + "..."
    return masked


def _candidate_ok(rule, candidate: str) -> bool:
    if rule.value_group and is_placeholder(candidate):
        return False
    if rule.needs_entropy:
        if len(candidate) < 12:
            return False
        entropy = shannon_entropy(candidate)
        has_mix = any(c.isdigit() for c in candidate) and any(c.isalpha() for c in candidate)
        if entropy < 3.2 and not (has_mix and len(candidate) >= 16):
            return False
    return True


def scan_line(line: str) -> list[tuple[int, int, object]]:
    """Return (start, end, rule) tuples for every regex match on a line."""
    hits: list[tuple[int, int, object]] = []
    for rule in SECRET_RULES:
        for match in rule.pattern.finditer(line):
            start, end = match.start(), match.end()
            candidate = match.group(rule.value_group) if rule.value_group else match.group(0)
            if not candidate:
                continue
            if not _candidate_ok(rule, candidate):
                continue
            hits.append((start, end, rule))
    return hits


def scan_text(text: str, file_path: str, commit_sha: str | None = None, start_line: int = 1) -> list[Finding]:
    findings: list[Finding] = []
    for offset, raw_line in enumerate(text.splitlines()):
        line = raw_line[:MAX_LINE_SCAN]
        hits = scan_line(line)
        if not hits:
            continue
        # Prefer the most severe rule when matches overlap, then drop overlaps.
        line_findings: list[tuple[int, int, object]] = []
        for start, end, rule in sorted(hits, key=lambda h: (-SEVERITY_ORDER[h[2].severity], -(h[1] - h[0]))):
            if any(not (end <= s or start >= e) for s, e, _ in line_findings):
                continue
            line_findings.append((start, end, rule))
        spans = [(s, e) for s, e, _ in line_findings]
        excerpt = _masked_excerpt(line, spans)
        for _, _, rule in line_findings:
            findings.append(
                Finding(
                    rule_id=rule.id,
                    category=rule.category,
                    severity=rule.severity,
                    file_path=file_path,
                    line=start_line + offset,
                    masked_excerpt=excerpt,
                    commit_sha=commit_sha,
                )
            )
    return findings


def scan_file(path: Path, rel_path: str, max_bytes: int, commit_sha: str | None = None) -> tuple[list[Finding], str]:
    """Scan one file. Returns (findings, status) where status is ok|binary|skipped."""
    findings: list[Finding] = []
    for rule_id, category, severity, _ in is_sensitive_path(rel_path):
        findings.append(
            Finding(rule_id=rule_id, category=category, severity=severity, file_path=rel_path, line=0,
                    masked_excerpt=f"Sensitive file detected: {Path(rel_path).name}", commit_sha=commit_sha)
        )
    if is_skipped_content_file(rel_path):
        return findings, "skipped"
    try:
        size = path.stat().st_size
        if size > max_bytes:
            return findings, "skipped"
        data = path.read_bytes()
    except OSError:
        return findings, "skipped"
    if b"\x00" in data[:1024]:
        return findings, "binary"
    text = data.decode("utf-8", errors="replace")
    findings.extend(scan_text(text, rel_path, commit_sha=commit_sha))
    return findings, "ok"


def scan_directory(root: Path, max_files: int = 20_000, max_bytes: int = 1_000_000) -> ScanOutcome:
    outcome = ScanOutcome()
    root = root.resolve()
    scanned_paths = 0
    for current, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in EXCLUDED_DIRS and not (Path(current) / d).is_symlink())
        for name in sorted(files):
            path = Path(current) / name
            if path.is_symlink():
                continue
            if scanned_paths >= max_files:
                outcome.notes.append(f"File limit of {max_files} reached; remaining files were not scanned.")
                return outcome
            scanned_paths += 1
            rel = path.relative_to(root).as_posix()
            findings, status = scan_file(path, rel, max_bytes)
            outcome.findings.extend(findings)
            if status == "ok":
                outcome.files_scanned += 1
            elif status == "binary":
                outcome.binary_files += 1
            elif status == "skipped" and not findings:
                outcome.skipped_files += 1
    return outcome


_HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")


def parse_patch_added_lines(patch: str) -> list[tuple[str, int, str]]:
    """Parse a unified git patch into (file_path, line_number, added_line_text)."""
    rows: list[tuple[str, int, str]] = []
    current_file: str | None = None
    next_line = 0
    for raw in patch.splitlines():
        if raw.startswith("diff --git "):
            current_file = None
            continue
        if raw.startswith("+++ "):
            target = raw[4:].strip()
            if target == "/dev/null":
                current_file = None
            else:
                if target.startswith('"') and target.endswith('"'):
                    target = target[1:-1]
                current_file = target[2:] if target.startswith(("b/", "a/")) else target
            continue
        if raw.startswith("--- "):
            continue
        if raw.startswith("@@"):
            match = _HUNK.match(raw)
            if match:
                next_line = int(match.group(1))
            continue
        if current_file is None:
            continue
        if raw.startswith("+") and not raw.startswith("+++"):
            rows.append((current_file, next_line, raw[1:]))
            next_line += 1
        elif raw.startswith("-") and not raw.startswith("---"):
            continue
        elif raw.startswith("\\"):
            continue
        elif next_line > 0:
            next_line += 1
    return rows


def scan_staged(root: Path, git: GitService) -> ScanOutcome:
    outcome = ScanOutcome()
    staged = git.staged_files(root)
    for rel in staged:
        for rule_id, category, severity, _ in is_sensitive_path(rel):
            outcome.findings.append(
                Finding(rule_id=rule_id, category=category, severity=severity, file_path=rel, line=0,
                        masked_excerpt=f"Sensitive file staged: {Path(rel).name}")
            )
        if is_skipped_content_file(rel):
            continue
        content = git.show_file_staged(root, rel)
        if content is None or "\x00" in content[:1024]:
            continue
        outcome.findings.extend(scan_text(content, rel))
        outcome.files_scanned += 1
    outcome.findings = _dedupe(outcome.findings)
    return outcome


def scan_commits(root: Path, git: GitService, shas: list[str]) -> ScanOutcome:
    outcome = ScanOutcome()
    for sha in shas:
        for rel in git.commit_files(root, sha):
            for rule_id, category, severity, _ in is_sensitive_path(rel):
                outcome.findings.append(
                    Finding(rule_id=rule_id, category=category, severity=severity, file_path=rel, line=0,
                            masked_excerpt=f"Sensitive file in commit {sha[:7]}: {Path(rel).name}", commit_sha=sha)
                )
        patch = git.show_patch(root, sha)
        added = parse_patch_added_lines(patch)
        files_touched = {f for f, _, _ in added}
        outcome.files_scanned += len(files_touched)
        for file_path, line_no, text_line in added:
            if is_skipped_content_file(file_path):
                continue
            finding_start = len(outcome.findings)
            outcome.findings.extend(scan_text(text_line, file_path, commit_sha=sha, start_line=line_no))
            for f in outcome.findings[finding_start:]:
                f.line = line_no
    outcome.findings = _dedupe(outcome.findings)
    return outcome


def _dedupe(findings: list[Finding]) -> list[Finding]:
    seen: set[tuple] = set()
    unique: list[Finding] = []
    for f in findings:
        key = (f.rule_id, f.file_path, f.line, f.commit_sha)
        if key in seen:
            continue
        seen.add(key)
        unique.append(f)
    return unique


class GitleaksScanner:
    """Optional integration with the Gitleaks CLI when it is installed."""

    def __init__(self, binary: str = "gitleaks"):
        self.binary = binary

    def version(self) -> str | None:
        try:
            proc = subprocess.run([self.binary, "version"], capture_output=True, text=True, timeout=15)
        except (OSError, subprocess.TimeoutExpired):
            return None
        return proc.stdout.strip() if proc.returncode == 0 else None

    def available(self) -> bool:
        return self.version() is not None

    def scan_directory(self, root: Path) -> tuple[list[Finding], str | None]:
        """Run gitleaks with JSON output. Returns (findings, error_note)."""
        report = Path(tempfile.mkstemp(prefix="repopilot-gitleaks-", suffix=".json")[1])
        try:
            proc = subprocess.run(
                [self.binary, "detect", "--no-git", "--source", str(root), "--report-format", "json",
                 "--report-path", str(report), "--no-banner", "--redact"],
                capture_output=True, text=True, timeout=300,
            )
            if not report.exists() or report.stat().st_size == 0:
                if proc.returncode not in (0, 1):
                    return [], "Gitleaks did not produce a report."
                return [], None
            data = json.loads(report.read_text(encoding="utf-8"))
            findings: list[Finding] = []
            for item in data or []:
                rule_id = str(item.get("RuleID") or "gitleaks-rule")
                severity = "high"
                for tag in item.get("Tags") or []:
                    if str(tag).lower() in SEVERITY_ORDER:
                        severity = str(tag).lower()
                        break
                match_text = str(item.get("Match") or "")
                findings.append(
                    Finding(
                        rule_id=f"GL-{rule_id}",
                        category=str(item.get("Description") or "Gitleaks finding")[:120],
                        severity=severity,
                        file_path=str(item.get("File") or ""),
                        line=int(item.get("StartLine") or 0),
                        masked_excerpt=redact_text(match_text.replace("\n", " "))[:EXCERPT_LENGTH],
                        commit_sha=item.get("Commit") or None,
                    )
                )
            return findings, None
        except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError):
            return [], "Gitleaks scan failed to run."
        finally:
            try:
                report.unlink(missing_ok=True)
            except OSError:
                pass
