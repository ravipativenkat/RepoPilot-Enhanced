# RepoPilot

RepoPilot is a local-first developer workspace for preparing repositories, checking security, coordinating branch work, and connecting approved changes to GitHub. It runs a FastAPI backend, local SQLite database, and React interface on your Windows computer.

## Implemented product areas

### Repository setup and security
- Detects project languages, frameworks, dependency files, environment variable references, tests, CI and repository setup gaps.
- Previews generated files before applying them: .gitignore, README.md, CONTRIBUTING.md, LICENSE and .env.example.
- Scans working files, staged changes and Git history for common credentials and sensitive files. Findings mask secret values and show the file, line and remediation guidance.
- Security Center can preview and apply safe `.gitignore` protections without deleting local configuration files. A real credential still must be rotated at its provider before it is removed from code.
- Blocks commit and push operations while secret findings remain, with an audited reason required for a bypass.
- Runs a static security audit for selected risky patterns and highlights controls that need human review, including authentication, authorization, rate limits, password storage, database access, dependency advisories and clock settings.

### GitHub and code integration
- Connect GitHub from Settings → GitHub connection using GitHub CLI browser sign-in or a personal access token.
- Create a private GitHub repository and push from the project workflow after a clear confirmation.
- Fetch branches, create and switch local branches, compare contributor branches for conflicts, overlapping files and missing relative imports.
- List pull requests, create one from a pushed branch, and inspect CI checks, reviews, comments and merge readiness.
- GitHub tokens entered in the UI are kept in backend memory only for the current run. GitHub CLI stores its own sign-in credential. Existing repository work needs access to the selected repository. New-repository creation needs GitHub repository creation permission.

### Team workflow and reporting
- Keep a local contributor roster with GitHub usernames and planning roles.
- Plan work in a drag-and-drop Kanban board with project, assignee, branch, pull-request, commit and due-date fields.
- Filter reports by period and project; export CSV or JSON, print to PDF, and save report snapshots locally.

## Local collaboration limits

The team roster and its role labels are planning metadata. RepoPilot is a single-user local desktop tool: it does not create sign-in accounts or enforce access control for other people on this computer. GitHub repository permissions, branch protections and required reviews are enforced by GitHub. The integration preview explains potential merge issues; a developer still reviews and merges the code.

The security audit is a static check, not a certification. It cannot prove that every application route is authorized, every credential is safe, or every dependency is free from advisories. Run the project's own build, tests and deployment checks before release.

## Requirements

- Python 3.11 or newer
- Node.js 20 or newer with npm
- Git for Windows on PATH
- Optional: GitHub CLI (gh) for browser sign-in
- Optional: Gitleaks for an additional secret scanner pass

## Start on Windows

Open the extracted RepoPilot folder and double-click Start-RepoPilot.cmd. If this is the first run and packages are not installed, open PowerShell in this folder and run:

~~~powershell
Set-ExecutionPolicy -Scope Process Bypass
.\start-repopilot.ps1 -InstallDependencies
~~~

Later starts can use Start-RepoPilot.cmd or:

~~~powershell
.\start-repopilot.ps1
~~~

The launcher opens backend and frontend consoles, binds both services to loopback, and prints the local URL. If the default port is occupied, it chooses a nearby free port. Leave those consoles open while using RepoPilot; press Ctrl+C in each to stop the services.

## Connect GitHub

1. Open Settings → GitHub connection.
2. For the recommended CLI flow, install GitHub CLI, press Connect with GitHub CLI, and finish sign-in in the terminal/browser.
3. Or create a fine-grained personal access token restricted to the repository you need, with the minimum required permissions, then paste it into Connect with a token.
4. Return to Branches & PRs and select a project with a GitHub remote.
5. Fetch the contributor branch, run Review integration, and fix any reported conflicts or missing imports. Push the branch before creating its pull request.

For an existing repository, the token needs repository access, Contents read/write, Pull requests read/write and Metadata read. Creating a new repository additionally needs Repository creation or Administration write permission.

## Manual startup

Backend:

~~~powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
~~~

Frontend, in another PowerShell window:

~~~powershell
cd frontend
npm ci
npm run dev
~~~

Open the frontend URL printed by Vite. The API runs at http://127.0.0.1:8000 and its local API reference is at http://127.0.0.1:8000/api/docs.

## Project data

Project files stay in their original folders. RepoPilot stores its SQLite database, logs and backups in backend/data by default. GitHub operations send requested API calls to GitHub and Git operations can push repository content to the selected remote. Never commit credentials; use the security scan and rotate any exposed key.

Settings are read from backend/.env when present. Common options:

| Variable | Purpose |
| --- | --- |
| REPOPILOT_DATA_DIR | SQLite database, logs and backups folder |
| REPOPILOT_ALLOWED_ORIGINS | Browser origins accepted by the API |
| REPOPILOT_API_TOKEN | Optional token for scripted API use; the UI does not send this token |
| REPOPILOT_GITHUB_TOKEN | Optional GitHub API token, preferred over CLI credentials unless a temporary UI token is connected |
| REPOPILOT_MAX_SCAN_FILES | Maximum number of files scanned |

## Build

Create the frontend production bundle:

~~~powershell
cd frontend
npm run build
~~~

Compile backend Python modules:

~~~powershell
cd backend
.\.venv\Scripts\python.exe -m compileall -q app
~~~

The project includes a pytest suite under backend/tests; run it when you want to verify behavior changes.
