from pathlib import Path

from app.core.redaction import redact_text
from app.security.guidance import DEFAULT_GUIDANCE, GUIDANCE, guidance_for
from app.security.rules import SECRET_RULES, is_placeholder, is_sensitive_path
from app.security.scanner import GitleaksScanner, scan_directory, scan_text


def _aws_key() -> str:
    # AWS's published documentation example key, assembled at runtime.
    return "AKIA" + "IOSFODNN7EXAMPLE"


def _gh_token() -> str:
    return "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"


def _private_key_header() -> str:
    return "-----BEGIN " + "RSA PRIVATE KEY-----"


DB_PASSWORD = "Sup3r" + "S3cretPass"
PASSWORD_VALUE = "Tr0ub" + "4dor&3x"
DATABASE_URL = "postgres://app:" + DB_PASSWORD + "@db.example.com:5432/app"


def test_scan_text_detects_secrets_and_masks_them():
    text = "\n".join([
        f'AWS_KEY = "{_aws_key()}"',
        f'GITHUB_TOKEN = "{_gh_token()}"',
        _private_key_header(),
        f'DATABASE_URL = "{DATABASE_URL}"',
        'password = "' + PASSWORD_VALUE + '"',
    ])
    findings = scan_text(text, "config.py")
    rule_ids = {f.rule_id for f in findings}
    assert {"SEC-AWS-KEY", "SEC-GITHUB-TOKEN", "SEC-PRIVATE-KEY", "SEC-DB-URL", "SEC-PASSWORD"} <= rule_ids
    for finding in findings:
        assert _aws_key() not in finding.masked_excerpt
        assert _gh_token() not in finding.masked_excerpt
        assert DB_PASSWORD not in finding.masked_excerpt
        assert PASSWORD_VALUE not in finding.masked_excerpt
        assert "***" in finding.masked_excerpt
    lines = {f.rule_id: f.line for f in findings}
    assert lines["SEC-AWS-KEY"] == 1
    assert lines["SEC-GITHUB-TOKEN"] == 2
    assert lines["SEC-PRIVATE-KEY"] == 3


def test_placeholders_and_env_references_are_not_flagged():
    text = "\n".join([
        'api_key = os.environ["API_KEY"]',
        'api_key = os.getenv("API_KEY")',
        "secret_key = process.env.SECRET_KEY",
        'password = "your_password_here"',
        'secret_key = "${SECRET_KEY}"',
        'api_key = "changeme123"',
        "token = get_token_from_vault()",
        "password = '{{ password }}'",
        'jwt_secret = "placeholder"',
        'client_secret = "xxxxxxxxxxxxxxxx"',
    ])
    assert scan_text(text, "settings.py") == []


def test_entropy_rule_requires_random_looking_value():
    weak = 'api_key = "aaaaaaaaaaaaaaaaaaaaaaaa"'
    assert scan_text(weak, "a.py") == []
    strong = 'api_key = "' + "q8Zr2LmN" + "7vXp4TbW9sKc" + '"'
    findings = scan_text(strong, "a.py")
    assert [f.rule_id for f in findings] == ["SEC-API-KEY"]
    assert "q8Zr2LmN7vXp4TbW9sKc" not in findings[0].masked_excerpt


def test_is_placeholder_helper():
    assert is_placeholder("your_api_key") is True
    assert is_placeholder("os.environ") is True
    assert is_placeholder("get_api_key_from_env") is True
    assert is_placeholder("abcd") is True
    assert is_placeholder("q8Zr2LmN7vXp4TbW9sKc") is False


def test_sensitive_file_names():
    assert is_sensitive_path(".env")[0][0] == "SEC-ENV-FILE"
    assert is_sensitive_path(".env.production")[0][0] == "SEC-ENV-FILE"
    assert is_sensitive_path(".env.example") == []
    assert is_sensitive_path(".env.sample") == []
    assert is_sensitive_path("certs/server.pem")[0][0] == "SEC-KEY-FILE"
    assert is_sensitive_path("deploy/id_rsa")[0][0] == "SEC-SSH-KEY"
    assert is_sensitive_path(".npmrc")[0][0] == "SEC-CREDENTIALS-CONFIG"
    assert is_sensitive_path("credentials.json")[0][0] == "SEC-CREDENTIALS-FILE"
    assert is_sensitive_path("service-account-prod.json")[0][0] == "SEC-SERVICE-ACCOUNT-FILE"
    assert is_sensitive_path("src/app.py") == []


def test_scan_directory_reports_sensitive_files_and_skips_binary_and_lockfiles(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text(f'KEY = "{_aws_key()}"\n', encoding="utf-8")
    (tmp_path / ".env").write_text("SECRET=value\n", encoding="utf-8")
    (tmp_path / ".env.example").write_text("SECRET=\n", encoding="utf-8")
    (tmp_path / "package-lock.json").write_text('{"token": "' + _gh_token() + '"}\n', encoding="utf-8")
    (tmp_path / "logo.png").write_bytes(b"\x89PNG\x00\x00\x00binary" + _gh_token().encode())
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "leak.js").write_text(f'KEY = "{_aws_key()}"\n', encoding="utf-8")

    outcome = scan_directory(tmp_path)
    by_file = {(f.file_path, f.rule_id) for f in outcome.findings}
    assert ("src/app.py", "SEC-AWS-KEY") in by_file
    assert (".env", "SEC-ENV-FILE") in by_file
    assert all(f.file_path != ".env.example" for f in outcome.findings)
    assert all(f.file_path != "package-lock.json" for f in outcome.findings)
    assert all(f.file_path != "logo.png" for f in outcome.findings)
    assert all("node_modules" not in f.file_path for f in outcome.findings)
    assert outcome.binary_files == 1
    assert outcome.files_scanned >= 2


def test_guidance_exists_for_every_rule_and_default():
    for rule in SECRET_RULES:
        assert rule.id in GUIDANCE, rule.id
        guidance = guidance_for(rule.id)
        assert guidance["rotate_steps"]
        assert guidance["explanation"]
    assert guidance_for("unknown-rule") is DEFAULT_GUIDANCE
    assert guidance_for("GL-some-gitleaks-rule")["rotate_steps"]


def test_redaction_masks_credentials_in_text():
    text = "fatal: https://user:" + "ghp_secretpass" + "@github.com/org/repo.git and password=" + PASSWORD_VALUE
    redacted = redact_text(text)
    assert "ghp_secretpass" not in redacted
    assert PASSWORD_VALUE not in redacted
    assert "***REDACTED***" in redacted


def test_gitleaks_missing_binary_is_reported_unavailable():
    scanner = GitleaksScanner(binary="definitely-not-installed-gitleaks-xyz")
    assert scanner.available() is False
    findings, note = scanner.scan_directory(Path("."))
    assert findings == []
    assert note == "Gitleaks scan failed to run."
