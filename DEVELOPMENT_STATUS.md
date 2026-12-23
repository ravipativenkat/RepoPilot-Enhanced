# RepoPilot — Development Status

Last updated: 2026-12-23

## Product status

The workspace now covers repository setup, security review, GitHub collaboration, team planning and reporting in one local app. The main screens are Dashboard, My Projects, Security Center, Project Health, Activity Log, Branches & PRs, Team Workspace, Tasks & Kanban, Reports, and Settings.

### GitHub and branch workflow
- GitHub connection is available in Settings by GitHub CLI browser sign-in or temporary personal access token.
- Connection status shows the account and credential source. UI-entered tokens stay in backend memory until the process stops.
- Users can create a private repository and push after an explicit confirmation.
- The Branches & PRs screen supports local branch creation and switching, remote fetch, merge preview, pull request listing and creation, CI checks, reviews, comments and merge readiness.
- Creating a pull request requires a pushed head branch and a final user confirmation.

### Team and task workflow
- Local contributor roster supports GitHub usernames and planning roles.
- Kanban tasks can be assigned to contributors and projects, tracked by status, and linked to branch names, pull-request URLs, commit SHAs and due dates.
- Board cards support drag and drop between workflow states.

### Reports
- Reports show project readiness, security scan findings, task status and recent operations.
- Users can filter by project and time range, export CSV or JSON, print to PDF, save named snapshots and export snapshots later.

### Security and local operation
- Secret scanning covers working files, staged changes and commit history. Findings are masked, and blocking commit/push checks require an audited bypass reason.
- Security Center offers a preview and confirmation flow to add `.gitignore` protections without deleting local environment files. Provider credentials still require rotation at their source.
- Static audit results show risky patterns and separate controls that need manual review.
- The API binds to loopback and applies local request guard checks, rate limits, body-size limits, and browser security headers.
- Project content and local application data remain on the computer unless the user performs a GitHub push or another explicit external action.

## Verification

- Frontend production build: passed with `npm run build`.
- Backend Python syntax compilation: passed with `python -m compileall -q app`.
- Built-in scan of the registered project files: 103 files scanned, 0 findings after cleanup.
- Live check: the current UI loads the report and GitHub connection screens; the report API and saved-snapshot endpoint respond on the launcher-selected backend port.
- The full backend pytest suite has not been run for this feature update.

## Boundaries and known limitations

- RepoPilot is a single-user local desktop app. Team members and role labels are planning metadata; they do not create accounts or enforce authorization for other users. GitHub permissions, branch protections and required reviews remain configured in GitHub.
- Branch integration previews are read-only and do not merge code. A developer must review the change, run the repository's own checks and complete the merge in the normal Git/GitHub workflow.
- Security scanning and static audit rules are a safety aid. They can miss secrets or flag test fixtures, and cannot prove that all application routes, dependencies or runtime settings are secure.
- A manual report snapshot is saved on request. Scheduled scans, scheduled reports and background watchers are not part of this local app.
- GitHub CLI and Gitleaks are optional external tools. Without Gitleaks, the built-in secret scanner still runs.
- The frontend does not send REPOPILOT_API_TOKEN; that setting is available for scripted API calls.
- Existing backend test fixtures include dummy credential-like strings that may be reported by the pattern scanner.

