"""Detection rules for the built-in Security Guardian."""

import math
import re
from dataclasses import dataclass

SEVERITY_ORDER = {"critical": 4, "high": 3, "medium": 2, "low": 1}


@dataclass(frozen=True)
class SecretRule:
    id: str
    category: str
    severity: str
    pattern: re.Pattern
    value_group: int = 0
    needs_entropy: bool = False


SECRET_RULES: tuple[SecretRule, ...] = (
    SecretRule(
        "SEC-AWS-KEY", "AWS access key ID", "critical",
        re.compile(r"\b(?:AKIA|ASIA|ABIA|ACCA)[0-9A-Z]{16}\b"),
    ),
    SecretRule(
        "SEC-GITHUB-TOKEN", "GitHub token", "critical",
        re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36,}\b|\bgithub_pat_[A-Za-z0-9_]{22,}\b"),
    ),
    SecretRule(
        "SEC-PRIVATE-KEY", "Private key block", "critical",
        re.compile(r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----"),
    ),
    SecretRule(
        "SEC-SERVICE-ACCOUNT", "Service account credential file", "high",
        re.compile(r'"type"\s*:\s*"service_account"'),
    ),
    SecretRule(
        "SEC-SLACK-TOKEN", "Slack token", "high",
        re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),
    ),
    SecretRule(
        "SEC-STRIPE-KEY", "Stripe secret key", "high",
        re.compile(r"\b(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{16,}\b"),
    ),
    SecretRule(
        "SEC-OPENAI-KEY", "OpenAI-style secret key", "high",
        re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_\-]{20,}\b"),
    ),
    SecretRule(
        "SEC-GOOGLE-API-KEY", "Google API key", "high",
        re.compile(r"\bAIza[0-9A-Za-z\-_]{35}\b"),
    ),
    SecretRule(
        "SEC-AWS-SECRET", "AWS secret access key", "high",
        re.compile(r"(?i)\baws[_\-]?(?:secret[_\-]?)?(?:access[_\-]?)?key\b\s*[:=]\s*['\"]?([A-Za-z0-9/+=]{32,48})['\"]?"),
        value_group=1, needs_entropy=True,
    ),
    SecretRule(
        "SEC-DB-URL", "Database URL with credentials", "high",
        re.compile(r"\b(?:postgres(?:ql)?|mysql|mariadb|mongodb(?:\+srv)?|redis|amqp|mssql)://[^:/\s'\"@]+:([^@\s'\"]+)@"),
        value_group=1,
    ),
    SecretRule(
        "SEC-BASIC-AUTH", "Basic auth credentials in URL", "high",
        re.compile(r"https?://([^:/\s'\"@]+:[^@\s'\"]+)@[^\s'\"]+"),
        value_group=1,
    ),
    SecretRule(
        "SEC-JWT-SECRET", "JWT signing secret", "high",
        re.compile(r"(?i)\b(?:jwt|jws)[_\-]?(?:secret|key|signing[_\-]?key)\b\s*[:=]\s*['\"]?([A-Za-z0-9_\-./+=]{4,})['\"]?"),
        value_group=1,
    ),
    SecretRule(
        "SEC-OAUTH-SECRET", "OAuth / client secret", "high",
        re.compile(r"(?i)\b(?:client[_\-]?secret|oauth[_\-]?secret|consumer[_\-]?secret)\b\s*[:=]\s*['\"]?([A-Za-z0-9_\-./+=]{8,})['\"]?"),
        value_group=1, needs_entropy=True,
    ),
    SecretRule(
        "SEC-API-KEY", "API key / access token", "high",
        re.compile(r"(?i)\b(?:api[_\-]?key|apikey|secret[_\-]?key|access[_\-]?token|auth[_\-]?token|private[_\-]?token)\b\s*[:=]\s*['\"]?([A-Za-z0-9_\-./+=]{8,})['\"]?"),
        value_group=1, needs_entropy=True,
    ),
    SecretRule(
        "SEC-BEARER", "Hard-coded bearer token", "medium",
        re.compile(r"(?i)['\"]?authorization['\"]?\s*[:=]\s*['\"]bearer\s+([A-Za-z0-9._\-]{16,})['\"]"),
        value_group=1,
    ),
    SecretRule(
        "SEC-PASSWORD", "Hard-coded password", "medium",
        re.compile(r"(?i)\b(?:password|passwd|db_pass(?:word)?)\b\s*[:=]\s*['\"]([^'\"\s]{6,})['\"]"),
        value_group=1,
    ),
)

SENSITIVE_FILE_RULES: tuple[tuple[re.Pattern, str, str, str], ...] = (
    (re.compile(r"(^|/)\.env(\.[^/]+)?$"), "SEC-ENV-FILE", "Environment file (may contain secrets)", "high"),
    (re.compile(r"\.(pem|key|p12|pfx|jks|keystore|ppk)$"), "SEC-KEY-FILE", "Private key / certificate file", "critical"),
    (re.compile(r"(^|/)id_(rsa|dsa|ecdsa|ed25519)$"), "SEC-SSH-KEY", "SSH private key file", "critical"),
    (re.compile(r"(^|/)(\.npmrc|\.pypirc|\.netrc|\.htpasswd)$"), "SEC-CREDENTIALS-CONFIG", "Credential configuration file", "high"),
    (re.compile(r"(^|/)(credentials|secrets?)(\.[\w.]+)?\.json$"), "SEC-CREDENTIALS-FILE", "Credentials file", "high"),
    (re.compile(r"(^|/)service[-_]?account[^/]*\.json$"), "SEC-SERVICE-ACCOUNT-FILE", "Service account key file", "critical"),
)

ENV_EXAMPLE_NAMES = {".env.example", ".env.sample", ".env.template"}
LOCK_FILE_NAMES = {
    "package-lock.json", "pnpm-lock.yaml", "yarn.lock", "bun.lockb", "bun.lock",
    "uv.lock", "poetry.lock", "pdm.lock", "Pipfile.lock", "Cargo.lock", "go.sum",
    "composer.lock", "pubspec.lock", "gradle.lockfile",
}

PLACEHOLDER_MARKERS = (
    "your", "changeme", "change_me", "change-me", "example", "placeholder", "sample",
    "dummy", "fake", "xxxx", "<", ">", "${", "{{", "process.env", "import.meta.env",
    "os.environ", "os.getenv", "getenv", "env(", "variable", "insert", "put_", "replace",
    "todo", "mysecret", "secret_here", "password_here", "hunter2", "letmein", "123456",
    "abcdef", "qwerty", "redacted", "masked", "not_a", "not-a", "none", "null",
    "undefined", "lorem", "test", "demo", "****",
)
_IDENTIFIER = re.compile(r"^[a-z_]+$|^[a-z]+(?:[A-Z][a-z0-9]*)+$")


def shannon_entropy(value: str) -> float:
    if not value:
        return 0.0
    counts: dict[str, int] = {}
    for ch in value:
        counts[ch] = counts.get(ch, 0) + 1
    length = len(value)
    return -sum((c / length) * math.log2(c / length) for c in counts.values())


def is_placeholder(value: str) -> bool:
    stripped = value.strip().strip("'\"")
    lower = stripped.lower()
    if len(stripped) < 6:
        return True
    if len(set(stripped)) <= 1:
        return True
    if any(marker in lower for marker in PLACEHOLDER_MARKERS):
        return True
    if _IDENTIFIER.match(stripped):
        return True
    return False


def is_sensitive_path(rel_path: str) -> list[tuple[str, str, str, str]]:
    """Return matching (rule_id, category, severity, description) for sensitive file names."""
    posix = rel_path.replace("\\", "/")
    name = posix.rsplit("/", 1)[-1]
    if name in ENV_EXAMPLE_NAMES:
        return []
    matches = []
    for pattern, rule_id, category, severity in SENSITIVE_FILE_RULES:
        if pattern.search(posix):
            matches.append((rule_id, category, severity, "File name matches a sensitive-file pattern."))
    return matches


def is_skipped_content_file(rel_path: str) -> bool:
    name = rel_path.replace("\\", "/").rsplit("/", 1)[-1]
    if name in LOCK_FILE_NAMES:
        return True
    return name.endswith((".min.js", ".min.css", ".map", ".lock"))
