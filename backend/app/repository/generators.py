"""Generators for repository files (.gitignore, README, CONTRIBUTING, LICENSE, .env.example)."""

from datetime import datetime, timezone
from pathlib import Path

GITIGNORE_SECTIONS: dict[str, list[str]] = {
    "base": [
        "# OS files", ".DS_Store", "Thumbs.db", "Desktop.ini",
        "", "# Editors", ".idea/", ".vscode/*", "!.vscode/extensions.json", "*.swp", "*~",
        "", "# Logs", "*.log", "logs/",
        "", "# Environment and secrets", ".env", ".env.*", "!.env.example",
        "*.pem", "*.key", "*.p12", "*.pfx",
    ],
    "Python": [
        "# Python", "__pycache__/", "*.py[cod]", "*.egg-info/", ".venv/", "venv/",
        ".pytest_cache/", ".ruff_cache/", ".mypy_cache/", ".tox/", "build/", "dist/", ".coverage", "htmlcov/",
    ],
    "JavaScript": [
        "# Node", "node_modules/", "dist/", "build/", "coverage/", ".next/", "out/",
        "*.tsbuildinfo", "npm-debug.log*", "yarn-error.log*", "pnpm-debug.log*", ".cache/",
    ],
    "TypeScript": [
        "# Node", "node_modules/", "dist/", "build/", "coverage/", ".next/", "out/",
        "*.tsbuildinfo", "npm-debug.log*", "yarn-error.log*", "pnpm-debug.log*", ".cache/",
    ],
    "Go": ["# Go", "bin/", "*.test", "*.out", "coverage.out"],
    "Rust": ["# Rust", "target/", "Cargo.lock.orig"],
    "Java": ["# Java / Gradle / Maven", "*.class", "*.jar", "*.war", "target/", "build/", ".gradle/", "*.iml"],
    "Kotlin": ["# Java / Gradle / Maven", "*.class", "*.jar", "*.war", "target/", "build/", ".gradle/", "*.iml"],
    "C": ["# C / C++", "*.o", "*.obj", "*.a", "*.so", "*.dll", "*.exe", "build/", "cmake-build-*/"],
    "C++": ["# C / C++", "*.o", "*.obj", "*.a", "*.so", "*.dll", "*.exe", "build/", "cmake-build-*/"],
    "C#": ["# .NET", "bin/", "obj/", "*.user", ".vs/"],
    "PHP": ["# PHP", "vendor/", "*.cache"],
    "Dart": ["# Flutter / Dart", ".dart_tool/", ".flutter-plugins", ".packages", "build/", "*.iml"],
}


def _line_key(line: str) -> str:
    return line.strip()


def build_gitignore(detection: dict, existing: str | None = None) -> tuple[str, list[str]]:
    """Return (content, added_entries). Existing files are extended, never replaced."""
    languages = {l["name"] for l in detection.get("languages", [])}
    if detection.get("primary_language"):
        languages.add(detection["primary_language"])
    sections: list[str] = [*GITIGNORE_SECTIONS["base"]]
    included = {"base"}
    for lang in ("Python", "JavaScript", "TypeScript", "Go", "Rust", "Java", "Kotlin", "C", "C++", "C#", "PHP", "Dart"):
        if lang in languages and lang not in included:
            if lang in ("JavaScript", "TypeScript") and ({"JavaScript", "TypeScript"} & included):
                continue
            sections.append("")
            sections.extend(GITIGNORE_SECTIONS[lang])
            included.add(lang)
    if "JavaScript" in included and "TypeScript" in languages:
        sections.extend(["", "# TypeScript", "*.tsbuildinfo"])

    if existing is None:
        return "\n".join(sections).rstrip() + "\n", [s for s in sections if s and not s.startswith("#")]

    existing_keys = {_line_key(line) for line in existing.splitlines() if line.strip()}
    additions: list[str] = []
    for line in sections:
        stripped = _line_key(line)
        if not stripped or stripped.startswith("#"):
            continue
        if stripped not in existing_keys:
            additions.append(stripped)
    # Remove duplicates while keeping order.
    seen: set[str] = set()
    unique_additions = []
    for entry in additions:
        if entry not in seen:
            seen.add(entry)
            unique_additions.append(entry)
    if not unique_additions:
        return existing.rstrip() + "\n", []
    body = existing.rstrip() + "\n\n# Added by RepoPilot\n" + "\n".join(unique_additions) + "\n"
    return body, unique_additions


def build_readme(name: str, description: str, detection: dict) -> str:
    meta = detection.get("manifest_meta") or {}
    manifest_desc = None
    for section in meta.values():
        if isinstance(section, dict) and section.get("description"):
            manifest_desc = section["description"]
            break
    tagline = description or manifest_desc or "Add a short description of this project."
    lines: list[str] = [f"# {name}", "", tagline, ""]

    languages = detection.get("languages") or []
    frameworks = detection.get("frameworks") or []
    dep_managers = detection.get("dependency_managers") or []
    if languages or frameworks or dep_managers:
        lines += ["## Tech Stack", ""]
        if languages:
            lines.append("- **Languages:** " + ", ".join(l["name"] for l in languages))
        if frameworks:
            shown = [f for f in frameworks if f.get("category") not in ("Testing", "Code Quality", "Build Tool", "Styling")]
            if shown:
                lines.append("- **Frameworks and libraries:** " + ", ".join(f["name"] for f in shown))
        if dep_managers:
            lines.append("- **Dependency management:** " + ", ".join(dep_managers))
        lines.append("")

    install_steps = _install_steps(detection)
    run_steps = _run_steps(detection)
    if install_steps or run_steps:
        lines += ["## Getting Started", ""]
        lines += ["### Prerequisites", "", "- Git", ""]
        if install_steps:
            lines += ["### Installation", "", "```bash", *install_steps, "```", ""]
        if run_steps:
            lines += ["### Run", "", "```bash", *run_steps, "```", ""]

    top_level = detection.get("structure", {}).get("top_level") or []
    if top_level:
        lines += ["## Project Structure", "", "```text"]
        for entry in top_level[:25]:
            suffix = "/" if entry["type"] == "dir" else ""
            lines.append(f"{entry['name']}{suffix}")
        lines += ["```", ""]

    test_cmd = _test_command(detection)
    if test_cmd:
        lines += ["## Testing", "", "```bash", test_cmd, "```", ""]

    lines += [
        "## Contributing",
        "",
        "Contributions are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) before opening an issue or pull request.",
        "",
    ]
    if detection.get("documentation", {}).get("license"):
        lines += ["## License", "", "See the [LICENSE](LICENSE) file for details.", ""]
    else:
        lines += ["## License", "", "This project does not have a license file yet.", ""]
    return "\n".join(lines).rstrip() + "\n"


def _install_steps(detection: dict) -> list[str]:
    steps: list[str] = []
    managers = detection.get("dependency_managers") or []
    manifests = {Path(m).name for m in detection.get("manifests_found") or []}
    mapping = {
        "uv": "uv sync",
        "Poetry": "poetry install",
        "PDM": "pdm install",
        "Pipenv": "pipenv install",
        "pip": "pip install -r requirements.txt" if "requirements.txt" in manifests else "pip install -e .",
        "npm": "npm install",
        "pnpm": "pnpm install",
        "yarn": "yarn install",
        "bun": "bun install",
        "Cargo": "cargo build",
        "Go modules": "go mod download",
        "Composer": "composer install",
        "Maven": "mvn install",
        "Gradle": "./gradlew build",
        "NuGet": "dotnet restore",
        "pub": "flutter pub get",
    }
    for mgr in managers:
        if mgr in mapping:
            steps.append(mapping[mgr])
    return steps


def _run_steps(detection: dict) -> list[str]:
    steps: list[str] = []
    node_meta = (detection.get("manifest_meta") or {}).get("node") or {}
    scripts = node_meta.get("scripts") or {}
    for script in ("dev", "start"):
        if script in scripts:
            steps.append(f"npm run {script}" if script != "start" else "npm start")
            break
    if not steps:
        names = {entry["name"] for entry in detection.get("structure", {}).get("top_level", []) if entry["type"] == "file"}
        for candidate in ("main.py", "app.py", "manage.py", "main.go", "src/main.rs"):
            if candidate in names or (candidate == "src/main.rs" and "Cargo.toml" in {Path(m).name for m in detection.get("manifests_found") or []}):
                if candidate == "main.py":
                    steps.append("python main.py")
                elif candidate == "app.py":
                    steps.append("python app.py")
                elif candidate == "main.go":
                    steps.append("go run .")
                else:
                    steps.append("cargo run")
                break
    return steps


def _test_command(detection: dict) -> str | None:
    names = {Path(m).name for m in detection.get("manifests_found") or []}
    frameworks = {f["name"] for f in detection.get("frameworks") or []}
    tests = detection.get("tests") or {}
    if "pytest" in frameworks or (tests.get("has_tests") and "Python" in {l["name"] for l in detection.get("languages") or []}):
        return "pytest"
    if "Vitest" in frameworks:
        return "npx vitest"
    if "Jest" in frameworks:
        return "npm test"
    if "Cargo.toml" in names:
        return "cargo test"
    if "go.mod" in names:
        return "go test ./..."
    if "package.json" in names and "test" in (((detection.get("manifest_meta") or {}).get("node") or {}).get("scripts") or {}):
        return "npm test"
    if tests.get("has_tests"):
        return "# Add the command that runs your test suite"
    return None


def build_contributing(name: str) -> str:
    return f"""# Contributing to {name}

Thanks for your interest in improving {name}.

## Getting started

1. Fork the repository and create a branch from the default branch.
2. Follow the setup steps in the README.
3. Make your change in small, focused commits.

## Pull request checklist

- [ ] The change is focused on one problem or feature.
- [ ] Tests were added or updated where appropriate.
- [ ] The local test suite passes.
- [ ] No secrets, API keys, or `.env` files are included.
- [ ] Documentation was updated when behaviour changed.

## Commit messages

Use short, imperative subjects, for example `Add project detection for Go modules`.

## Reporting issues

Include steps to reproduce, the expected result, and the actual result. Remove any private data or credentials from logs and screenshots.

## Code of conduct

Be respectful and constructive. Harassment or personal attacks are not tolerated.
"""


LICENSE_TEMPLATES: dict[str, dict] = {
    "MIT": {
        "label": "MIT License",
        "spdx": "MIT",
        "body": """MIT License

Copyright (c) {year} {author}

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
""",
    },
    "BSD-3-Clause": {
        "label": "BSD 3-Clause License",
        "spdx": "BSD-3-Clause",
        "body": """BSD 3-Clause License

Copyright (c) {year} {author}

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

1. Redistributions of source code must retain the above copyright notice, this
   list of conditions and the following disclaimer.

2. Redistributions in binary form must reproduce the above copyright notice,
   this list of conditions and the following disclaimer in the documentation
   and/or other materials provided with the distribution.

3. Neither the name of the copyright holder nor the names of its
   contributors may be used to endorse or promote products derived from
   this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
""",
    },
    "ISC": {
        "label": "ISC License",
        "spdx": "ISC",
        "body": """ISC License

Copyright (c) {year} {author}

Permission to use, copy, modify, and/or distribute this software for any
purpose with or without fee is hereby granted, provided that the above
copyright notice and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES WITH
REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF MERCHANTABILITY
AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR ANY SPECIAL, DIRECT,
INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES WHATSOEVER RESULTING FROM
LOSS OF USE, DATA OR PROFITS, WHETHER IN AN ACTION OF CONTRACT, NEGLIGENCE OR
OTHER TORTIOUS ACTION, ARISING OUT OF OR IN CONNECTION WITH THE USE OR
PERFORMANCE OF THIS SOFTWARE.
""",
    },
    "Unlicense": {
        "label": "The Unlicense",
        "spdx": "Unlicense",
        "body": """This is free and unencumbered software released into the public domain.

Anyone is free to copy, modify, publish, use, compile, sell, or distribute this
software, either in source code form or as a compiled binary, for any purpose,
commercial or non-commercial, and by any means.

In jurisdictions that recognize copyright laws, the author or authors of this
software dedicate any and all copyright interest in the software to the public
domain. We make this dedication for the benefit of the public at large and to
the detriment of our heirs and successors. We intend this dedication to be an
overt act of relinquishment in perpetuity of all present and future rights to
this software under copyright law.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN
ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION
WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

For more information, please refer to <https://unlicense.org>
""",
    },
}


def build_license(kind: str, author: str, year: int | None = None) -> str:
    template = LICENSE_TEMPLATES.get(kind)
    if template is None:
        raise ValueError(f"Unsupported license type: {kind}")
    year = year or datetime.now(timezone.utc).year
    return template["body"].format(year=year, author=author.strip() or "The project authors")


def read_env_keys(project_path: Path) -> list[str]:
    """Return variable names only from a local .env file. Values are never read into output."""
    keys: list[str] = []
    env_file = project_path / ".env"
    if not env_file.is_file():
        return keys
    try:
        for line in env_file.read_text(encoding="utf-8", errors="replace").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            key = stripped.split("=", 1)[0].strip()
            if key.startswith("export "):
                key = key[len("export "):].strip()
            if key and key.replace("_", "").isalnum() and key not in keys:
                keys.append(key)
    except OSError:
        return keys
    return keys


def build_env_example(detection: dict, project_path: Path, existing: str | None = None) -> tuple[str, list[str]]:
    """Generate .env.example containing variable names and empty values only."""
    discovered = list(detection.get("env_vars") or [])
    for key in read_env_keys(project_path):
        if key not in discovered:
            discovered.append(key)
    existing_keys: set[str] = set()
    if existing:
        for line in existing.splitlines():
            stripped = line.strip()
            if stripped and not stripped.startswith("#") and "=" in stripped:
                existing_keys.add(stripped.split("=", 1)[0].strip())
    missing = [key for key in discovered if key not in existing_keys]
    header = (
        "# Environment variables used by this project.\n"
        "# Copy this file to .env and fill in real values locally.\n"
        "# Never commit the real .env file.\n\n"
    )
    if existing is None:
        body = header + "".join(f"{key}=\n" for key in discovered)
        if not discovered:
            body += "# No environment variables were detected in the code.\n# Add the names your app reads below.\n"
        return body, discovered
    if not missing:
        return existing.rstrip() + "\n", []
    addition = ("\n" if existing.strip() else "") + "# Added by RepoPilot\n" + "".join(f"{key}=\n" for key in missing)
    return existing.rstrip() + "\n" + addition, missing
