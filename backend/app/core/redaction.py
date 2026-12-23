"""Helpers that remove credential-looking values from logs and audit details."""

import re

_URL_USERINFO = re.compile(r"(https?://)([^/@\s]+)@")
_BEARER = re.compile(r"(?i)\b(bearer|token|basic)\s+[A-Za-z0-9._~+/=-]{8,}")
_ASSIGNED = re.compile(
    r"(?i)\b(password|passwd|pwd|secret|token|api[_-]?key|apikey|access[_-]?key|private[_-]?key)"
    r"(\s*[:=]\s*)(['\"]?)([^\s'\",;}]{4,})"
)
_LONG_TOKEN = re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr|github_pat|sk|pk|AKIA|AIza|xox[baprs])[A-Za-z0-9_-]{10,}\b")

MASK = "***REDACTED***"


def redact_text(text: str) -> str:
    """Replace anything that looks like a credential with a fixed mask."""
    if not text:
        return text
    text = _URL_USERINFO.sub(lambda m: f"{m.group(1)}{MASK}@", text)
    text = _BEARER.sub(lambda m: f"{m.group(1)} {MASK}", text)
    text = _ASSIGNED.sub(lambda m: f"{m.group(1)}{m.group(2)}{m.group(3)}{MASK}", text)
    text = _LONG_TOKEN.sub(MASK, text)
    return text


def redact_value(value):
    """Recursively redact strings inside JSON-like structures."""
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, dict):
        return {str(k): redact_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact_value(v) for v in value]
    return value
