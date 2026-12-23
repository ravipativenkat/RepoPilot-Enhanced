# RepoPilot

RepoPilot is a local-first developer workspace for preparing repositories, checking security, coordinating branch work, and connecting approved changes to GitHub. It runs a FastAPI backend, local SQLite database, and React interface on your Windows computer.

## Portfolio demo

Explore the [interactive read-only demo](https://ravipativenkat.github.io/RepoPilot-Enhanced/). It lists a static snapshot of public repository names and metadata from the GitHub profile; private repositories are excluded. The selected repository name is real, while all health scores, security findings, and team activity are clearly labeled sample data. The demo does not connect to GitHub, read repository files, or perform repository actions. The full application remains a local-first tool; see the local setup instructions below to run it.

To enable or refresh the Pages site, open **Settings → Pages** and select **Deploy from a branch**, branch **main**, folder **/docs**.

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
- GitHub tokens entered in the UI are kept in backend memory only for the current run and are used for GitHub API calls and HTTPS pushes without being written to Git configuration. GitHub CLI stores its own sign-in credential. The app shows the required permission when GitHub rejects an action.

### Team workflow and reporting
- Keep a local contributor roster with GitHub usernames and planning roles.
- Plan work in a drag-and-drop Kanban board with project, assignee, branch, pull-request, commit and due-date fields.
- Filter reports by period and project; export CSV or JSON, print to PDF, and save report snapshots locally.

## Local profiles and collaboration limits

RepoPilot opens a local profile after GitHub sign-in and stores each profile's projects, tasks, settings, scans and activity in a separate SQLite database. Logging out hides that profile's workspace without deleting it. Existing single-user data is assigned to the first GitHub profile that signs in after this update. Only one profile can be active in the local backend at a time.

This remains a local desktop tool, not a public multi-user service. The active profile is process-wide, and people who can access the local app while a profile is signed in can use that profile. A public deployment needs per-browser authentication sessions and server-side tenant isolation. GitHub repository permissions, branch protections and required reviews are enforced by GitHub. The integration preview explains potential merge issues; a developer still reviews and merges the code.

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

1. Open Settings → GitHub connection and review the permission guide before connecting.
2. GitHub CLI sign-in requests GitHub CLI's broad `repo` access. Approve the CLI in the browser, then use Check status.
3. Or create a fine-grained personal access token and grant Contents: Read and write for pushes, Repository creation: Read and write when RepoPilot must create a repository, and Pull requests: Read and write only when using the PR tools. Metadata: Read is required and GitHub selects it automatically.
4. For pushes to an existing repository, include that repository in the token's Repository access selection. Paste the token into Connect with a token.
5. Return to Branches & PRs and select a project with a GitHub remote.
6. Fetch the contributor branch, run Review integration, and fix any reported conflicts or missing imports. Push the branch before creating its pull request.

Signing in confirms the GitHub identity, not that every permission is present. GitHub checks access for each operation. Creating a new repository needs Repository creation: Read and write (or the broader Administration: Read and write). Pushing needs Contents: Read and write. Creating a pull request needs Pull requests: Read and write.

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
