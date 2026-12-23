"""Safe remediation guidance for each category of finding."""

from app.security.rules import SECRET_RULES

_RULES_BY_ID = {rule.id: rule for rule in SECRET_RULES}

GUIDANCE: dict[str, dict] = {
    "SEC-AWS-KEY": {
        "type": "credential",
        "explanation": "An AWS access key ID was found in the project. Anyone with this key and its secret can use your AWS account.",
        "rotate_steps": [
            "Sign in to the AWS console and open IAM > Users > Security credentials.",
            "Deactivate, then delete the exposed access key.",
            "Create a new key and store it in your local environment or a secrets manager, never in code.",
            "Update the app to read it from an environment variable such as AWS_ACCESS_KEY_ID.",
        ],
        "env_hint": "AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY",
    },
    "SEC-GITHUB-TOKEN": {
        "type": "credential",
        "explanation": "A GitHub personal access token was found. Treat it as compromised.",
        "rotate_steps": [
            "Open GitHub Settings > Developer settings > Personal access tokens and revoke the token.",
            "Create a replacement token with the smallest scopes needed.",
            "Store it in an environment variable or git credential manager, never in the repository.",
        ],
        "env_hint": "GITHUB_TOKEN",
    },
    "SEC-PRIVATE-KEY": {
        "type": "credential",
        "explanation": "A private key was found in the project. Private keys must never be stored in a repository.",
        "rotate_steps": [
            "Generate a new key pair and replace the deployed key.",
            "Revoke the old public key on every server or service that trusts it.",
            "Remove the file from the project and add its pattern (for example *.pem) to .gitignore.",
        ],
        "env_hint": "Reference the key file path through an environment variable instead.",
    },
    "SEC-SERVICE-ACCOUNT": {
        "type": "credential",
        "explanation": "A cloud service account key was found.",
        "rotate_steps": [
            "Delete the service account key in your cloud console.",
            "Create a new key stored outside the repository.",
            "Use workload identity or environment variables where possible.",
        ],
        "env_hint": "GOOGLE_APPLICATION_CREDENTIALS",
    },
    "SEC-SLACK-TOKEN": {
        "type": "credential",
        "explanation": "A Slack token was found.",
        "rotate_steps": [
            "Revoke the token in the Slack API dashboard and reinstall the app if required.",
            "Store the new token as an environment variable.",
        ],
        "env_hint": "SLACK_TOKEN",
    },
    "SEC-STRIPE-KEY": {
        "type": "credential",
        "explanation": "A Stripe API key was found.",
        "rotate_steps": [
            "Roll the key in the Stripe dashboard (Developers > API keys).",
            "Store the new key in an environment variable or secret manager.",
        ],
        "env_hint": "STRIPE_SECRET_KEY",
    },
    "SEC-OPENAI-KEY": {
        "type": "credential",
        "explanation": "An OpenAI-style API key was found.",
        "rotate_steps": [
            "Revoke the key in the provider dashboard and create a new one.",
            "Store the new key as an environment variable.",
        ],
        "env_hint": "OPENAI_API_KEY",
    },
    "SEC-GOOGLE-API-KEY": {
        "type": "credential",
        "explanation": "A Google API key was found.",
        "rotate_steps": [
            "Regenerate or restrict the key in the Google Cloud console.",
            "Restrict it to the required APIs and origins, and move it to an environment variable.",
        ],
        "env_hint": "GOOGLE_API_KEY",
    },
    "SEC-AWS-SECRET": {
        "type": "credential",
        "explanation": "An AWS secret access key appears to be hard-coded.",
        "rotate_steps": [
            "Delete the access key pair in IAM and create a new one.",
            "Store the new secret as an environment variable or in a secrets manager.",
        ],
        "env_hint": "AWS_SECRET_ACCESS_KEY",
    },
    "SEC-DB-URL": {
        "type": "credential",
        "explanation": "A database connection URL with an embedded password was found.",
        "rotate_steps": [
            "Change the database user's password.",
            "Move the full URL into an environment variable (DATABASE_URL).",
            "If the URL was committed, treat the password as public.",
        ],
        "env_hint": "DATABASE_URL",
    },
    "SEC-BASIC-AUTH": {
        "type": "credential",
        "explanation": "Credentials embedded in a URL were found.",
        "rotate_steps": [
            "Change the password or token used in that URL.",
            "Pass credentials through environment variables or headers instead of the URL.",
        ],
        "env_hint": "Service-specific credential variable",
    },
    "SEC-JWT-SECRET": {
        "type": "signing_secret",
        "explanation": "A JWT signing secret is hard-coded. Anyone with it can forge valid tokens.",
        "rotate_steps": [
            "Generate a new long random secret (for example 32+ random bytes).",
            "Load it from an environment variable on the server.",
            "Rotating the secret invalidates all existing tokens, which is the expected safe outcome.",
        ],
        "env_hint": "JWT_SECRET",
    },
    "SEC-OAUTH-SECRET": {
        "type": "credential",
        "explanation": "An OAuth or client secret is hard-coded.",
        "rotate_steps": [
            "Reset the client secret in the identity provider console.",
            "Store the new secret in an environment variable or secret manager.",
        ],
        "env_hint": "OAUTH_CLIENT_SECRET",
    },
    "SEC-API-KEY": {
        "type": "credential",
        "explanation": "An API key or access token appears to be hard-coded.",
        "rotate_steps": [
            "Identify the service that issued the key and rotate it.",
            "Move the key to an environment variable and add the variable name to .env.example.",
        ],
        "env_hint": "SERVICE_API_KEY",
    },
    "SEC-BEARER": {
        "type": "credential",
        "explanation": "A bearer token is hard-coded in an Authorization value.",
        "rotate_steps": [
            "Revoke the token at the issuing service.",
            "Read the token from an environment variable or secret manager at runtime.",
        ],
        "env_hint": "API_TOKEN",
    },
    "SEC-PASSWORD": {
        "type": "credential",
        "explanation": "A password appears to be hard-coded.",
        "rotate_steps": [
            "Change that password.",
            "Load it from an environment variable or configuration that is not committed.",
        ],
        "env_hint": "DB_PASSWORD",
    },
    "SEC-ENV-FILE": {
        "type": "sensitive_file",
        "explanation": "An .env file is present. These files commonly hold secrets and should stay out of Git.",
        "rotate_steps": [
            "Confirm the file is listed in .gitignore.",
            "If it was ever committed or pushed, rotate every credential inside it and remove it from Git history.",
            "Create .env.example with key names and empty or placeholder values for teammates.",
        ],
        "env_hint": None,
    },
}

_FILE_GUIDANCE = {
    "SEC-KEY-FILE": {
        "type": "sensitive_file",
        "explanation": "A private key or certificate bundle was found in the project.",
        "rotate_steps": [
            "Replace the key or certificate and revoke the old one.",
            "Remove the file from the repository and ignore its pattern in .gitignore.",
            "If it was committed, purge it from Git history.",
        ],
        "env_hint": None,
    },
    "SEC-SSH-KEY": {
        "type": "sensitive_file",
        "explanation": "An SSH private key was found in the project.",
        "rotate_steps": [
            "Generate a new SSH key pair and remove the old public key from servers and GitHub.",
            "Keep private keys in ~/.ssh, never in a repository.",
        ],
        "env_hint": None,
    },
    "SEC-CREDENTIALS-CONFIG": {
        "type": "sensitive_file",
        "explanation": "A credential configuration file was found.",
        "rotate_steps": [
            "Rotate any tokens stored in this file.",
            "Remove it from the repository and ignore it in .gitignore.",
        ],
        "env_hint": None,
    },
    "SEC-CREDENTIALS-FILE": {
        "type": "sensitive_file",
        "explanation": "A credentials JSON file was found.",
        "rotate_steps": [
            "Rotate the credentials it contains.",
            "Store credentials outside the repository and load them from the environment.",
        ],
        "env_hint": None,
    },
    "SEC-SERVICE-ACCOUNT-FILE": {
        "type": "sensitive_file",
        "explanation": "A service account key file was found.",
        "rotate_steps": [
            "Delete the key in the cloud console and create a new one stored outside the repo.",
        ],
        "env_hint": None,
    },
}
GUIDANCE.update(_FILE_GUIDANCE)

DEFAULT_GUIDANCE = {
    "type": "credential",
    "explanation": "A possible secret was detected. Verify whether the value is real and sensitive.",
    "rotate_steps": [
        "If this is a real credential, rotate or revoke it at the issuing service.",
        "Remove it from the code and load it from an environment variable.",
        "If it was committed, remove it from Git history and add the file pattern to .gitignore.",
    ],
    "env_hint": None,
}

GITLEAKS_GUIDANCE = {
    "type": "credential",
    "explanation": "Gitleaks reported a possible secret.",
    "rotate_steps": [
        "If the value is real, rotate or revoke it at the issuing service.",
        "Move it to an environment variable and remove it from the repository.",
    ],
    "env_hint": None,
}

SECURITY_GITIGNORE_ENTRIES = [
    ".env",
    ".env.*",
    "!.env.example",
    "*.pem",
    "*.key",
    "*.p12",
    "*.pfx",
    "*.jks",
    ".npmrc",
    ".pypirc",
    ".netrc",
    "credentials.json",
    "service-account*.json",
]


def guidance_for(rule_id: str) -> dict:
    if rule_id.startswith("GL-"):
        return GITLEAKS_GUIDANCE
    return GUIDANCE.get(rule_id, DEFAULT_GUIDANCE)
