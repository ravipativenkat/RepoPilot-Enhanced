import { useCallback, useEffect, useState, type FormEvent } from 'react';
import {
  CheckCircle2,
  CloudUpload,
  FileCode2,
  FileKey,
  FilePlus2,
  FileText,
  GitBranch,
  GitCommitHorizontal,
  GitPullRequestArrow,
  Info,
  RefreshCw,
  Scale,
  ShieldAlert,
  Upload,
} from 'lucide-react';
import { api, ApiError, errorMessage } from '../../lib/api';
import { formatDateTime, shortSha } from '../../lib/format';
import type { Finding, GitStatus, ProjectDetail } from '../../lib/types';
import { ErrorBanner, Spinner, useToast } from '../ui';
import { FindingCard } from '../SecurityPanel';
import { Link } from 'react-router-dom';

type PlanKind = 'gitignore' | 'readme' | 'contributing' | 'license' | 'env_example' | 'bundle';

interface GhStatus {
  cli_available: boolean;
  cli_version: string | null;
  authenticated: boolean;
  token_source: string | null;
  account: string | null;
  message: string | null;
}

interface Blocked {
  action: 'commit' | 'push' | 'publish';
  message: string;
  findings: Finding[];
}

const GENERATORS: { kind: PlanKind; title: string; description: string; icon: typeof FileText; needsLicense?: boolean }[] = [
  { kind: 'gitignore', title: '.gitignore', description: 'Ignore rules for the detected stack plus .env files, keys and editor folders.', icon: FileCode2 },
  { kind: 'readme', title: 'README.md', description: 'README built from the detected language, frameworks, structure and run steps.', icon: FileText },
  { kind: 'contributing', title: 'CONTRIBUTING.md', description: 'Contribution guide with branching, commit and review conventions.', icon: GitPullRequestArrow },
  { kind: 'license', title: 'LICENSE', description: 'Choose MIT, BSD-3-Clause, ISC or Unlicense with your author name.', icon: Scale, needsLicense: true },
  { kind: 'env_example', title: '.env.example', description: 'Variable names found in code with empty values — never real secrets.', icon: FileKey },
  { kind: 'bundle', title: 'Starter bundle', description: 'Preview all missing starter files at once and approve them together.', icon: FilePlus2, needsLicense: true },
];

const findFiles = (raw: unknown): Finding[] => (Array.isArray(raw) ? (raw as Finding[]) : []);

export default function AutomationTab({
  project,
  refreshKey,
  onReload,
  openPlan,
}: {
  project: ProjectDetail;
  refreshKey: number;
  onReload: () => Promise<void>;
  openPlan: (kind: PlanKind, options?: Record<string, unknown>) => Promise<void>;
}) {
  const toast = useToast();
  const [licenseType, setLicenseType] = useState('MIT');
  const [author, setAuthor] = useState('');
  const [planning, setPlanning] = useState<PlanKind | null>(null);

  const [git, setGit] = useState<GitStatus | null>(null);
  const [gitLoading, setGitLoading] = useState(true);
  const [gitError, setGitError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const [branch, setBranch] = useState(project.default_branch || 'main');
  const [userName, setUserName] = useState('');
  const [userEmail, setUserEmail] = useState('');
  const [commitMessage, setCommitMessage] = useState('');
  const [includeAll, setIncludeAll] = useState(true);
  const [remote, setRemote] = useState('origin');
  const [pushBranch, setPushBranch] = useState(project.default_branch || 'main');

  const [blocked, setBlocked] = useState<Blocked | null>(null);
  const [bypassReason, setBypassReason] = useState('');

  const [gh, setGh] = useState<GhStatus | null>(null);
  const [repoName, setRepoName] = useState(project.name);
  const [visibility, setVisibility] = useState<'private' | 'public'>('private');
  const [ghDescription, setGhDescription] = useState(project.description || '');
  const [approvePublish, setApprovePublish] = useState(false);
  const [published, setPublished] = useState<{ html_url: string; full_name: string } | null>(null);
  const [publishError, setPublishError] = useState<string | null>(null);

  const loadGit = useCallback(async () => {
    try {
      const status = await api.get<GitStatus>(`/projects/${project.id}/git/status`);
      setGit(status);
      setGitError(null);
      if (status.branch) setPushBranch(status.branch);
      if (status.user.name && !userName) setUserName(status.user.name);
      if (status.user.email && !userEmail) setUserEmail(status.user.email);
    } catch (err) {
      setGitError(errorMessage(err));
    } finally {
      setGitLoading(false);
    }
  }, [project.id, userName, userEmail]);

  useEffect(() => {
    loadGit();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [project.id, refreshKey]);

  useEffect(() => {
    api
      .get<GhStatus>('/github/status')
      .then((status) => setGh(status))
      .catch(() => setGh(null));
  }, [project.id]);

  const reloadAll = useCallback(async () => {
    await Promise.all([loadGit(), onReload()]);
  }, [loadGit, onReload]);

  async function preview(kind: PlanKind, needsLicense?: boolean) {
    setPlanning(kind);
    try {
      const options: Record<string, unknown> = {};
      if (needsLicense) {
        options.license = licenseType;
        if (author.trim()) options.author = author.trim();
      }
      await openPlan(kind, options);
    } catch (err) {
      toast('error', errorMessage(err));
    } finally {
      setPlanning(null);
    }
  }

  function handleBlocked(err: unknown, action: Blocked['action']): boolean {
    if (err instanceof ApiError && err.code === 'security_blocked') {
      setBlocked({ action, message: err.message, findings: findFiles(err.data?.findings) });
      setBypassReason('');
      return true;
    }
    return false;
  }

  async function initGit(event: FormEvent) {
    event.preventDefault();
    setBusy('init');
    try {
      await api.post(`/projects/${project.id}/git/init`, { default_branch: branch.trim() || 'main', confirm: true });
      toast('success', 'Git repository initialized.');
      await reloadAll();
    } catch (err) {
      toast('error', errorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  async function saveUser(event: FormEvent) {
    event.preventDefault();
    setBusy('user');
    try {
      await api.post(`/projects/${project.id}/git/user`, { name: userName.trim(), email: userEmail.trim() });
      toast('success', 'Git author saved for this repository.');
      await loadGit();
    } catch (err) {
      toast('error', errorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  async function doCommit(event: FormEvent | null, bypass = false) {
    if (event) event.preventDefault();
    if (!commitMessage.trim()) return;
    if (bypass && !bypassReason.trim()) return;
    setBusy('commit');
    try {
      const result = await api.post<{ sha: string; files_committed: number; security: { bypassed: boolean } }>(
        `/projects/${project.id}/git/commit`,
        {
          message: commitMessage.trim(),
          include_all: includeAll,
          confirm: true,
          bypass_security: bypass,
          bypass_reason: bypass ? bypassReason.trim() : undefined,
        },
      );
      toast(
        result.security?.bypassed ? 'info' : 'success',
        `Committed ${shortSha(result.sha)} (${result.files_committed} file(s))${result.security?.bypassed ? ' with an audited security bypass.' : '.'}`,
      );
      setBlocked(null);
      setBypassReason('');
      setCommitMessage('');
      await reloadAll();
    } catch (err) {
      if (!handleBlocked(err, 'commit')) toast('error', errorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  async function doPush(bypass = false) {
    if (bypass && !bypassReason.trim()) return;
    setBusy('push');
    try {
      const result = await api.post<{ branch: string; commits_pushed: number; security: { bypassed: boolean } }>(
        `/projects/${project.id}/git/push`,
        {
          remote: remote.trim() || 'origin',
          branch: pushBranch.trim() || undefined,
          confirm: true,
          bypass_security: bypass,
          bypass_reason: bypass ? bypassReason.trim() : undefined,
        },
      );
      toast(
        result.security?.bypassed ? 'info' : 'success',
        `Pushed ${result.commits_pushed} commit(s) to ${remote.trim() || 'origin'}/${result.branch}${result.security?.bypassed ? ' with an audited security bypass.' : '.'}`,
      );
      setBlocked(null);
      setBypassReason('');
      await reloadAll();
    } catch (err) {
      if (!handleBlocked(err, 'push')) toast('error', errorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  async function doPublish(event: FormEvent, bypass = false) {
    event.preventDefault();
    if (!approvePublish && !bypass) return;
    if (bypass && !bypassReason.trim()) return;
    setPublishError(null);
    setBusy('publish');
    try {
      const result = await api.post<{
        repository: { html_url: string; full_name: string; visibility?: string };
        security: { bypassed: boolean };
        project: ProjectDetail;
      }>(`/projects/${project.id}/github/publish`, {
        repo_name: repoName.trim(),
        visibility,
        description: ghDescription.trim(),
        confirm: true,
        bypass_security: bypass,
        bypass_reason: bypass ? bypassReason.trim() : undefined,
      });
      setPublished({ html_url: result.repository.html_url, full_name: result.repository.full_name });
      setPublishError(null);
      setApprovePublish(false);
      setBlocked(null);
      toast('success', `Published to ${result.repository.full_name}.`);
      await reloadAll();
    } catch (err) {
      if (err instanceof ApiError && ['github_missing_permissions', 'github_push_permissions'].includes(err.code ?? '')) {
        setPublishError(err.message);
      } else if (!handleBlocked(err, 'publish')) toast('error', errorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  const blockedTitle =
    blocked?.action === 'commit'
      ? 'Commit blocked by Security Guardian'
      : blocked?.action === 'push'
        ? 'Push blocked by Security Guardian'
        : 'Publish blocked by Security Guardian';
  const bypassLabel =
    blocked?.action === 'commit' ? 'Commit with bypass' : blocked?.action === 'push' ? 'Push with bypass' : 'Publish with bypass';

  function runBypass() {
    if (blocked?.action === 'commit') doCommit(null, true);
    else if (blocked?.action === 'push') doPush(true);
    else if (blocked?.action === 'publish') doPublish({ preventDefault: () => undefined } as FormEvent, true);
  }

  return (
    <div className="space-y-5">
      <section className="card p-4">
        <h3 className="text-base font-semibold text-slate-900 dark:text-white">File generators</h3>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
          Every generator opens a preview first. Nothing is written until you approve and apply it.
        </p>

        <div className="mt-3 flex flex-wrap items-end gap-3 rounded-xl bg-slate-50 p-3 dark:bg-slate-800/50">
          <label className="block">
            <span className="label">License type</span>
            <select className="field" value={licenseType} onChange={(e) => setLicenseType(e.target.value)}>
              <option value="MIT">MIT</option>
              <option value="BSD-3-Clause">BSD-3-Clause</option>
              <option value="ISC">ISC</option>
              <option value="Unlicense">Unlicense</option>
            </select>
          </label>
          <label className="block min-w-[200px] flex-1">
            <span className="label">Author / copyright holder (optional)</span>
            <input className="field" value={author} onChange={(e) => setAuthor(e.target.value)} placeholder={project.description ? project.name : 'Your name'} />
          </label>
        </div>

        <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {GENERATORS.map((g) => {
            const Icon = g.icon;
            return (
              <div key={g.kind} className="flex flex-col rounded-xl border border-slate-200 p-3 dark:border-slate-800">
                <div className="flex items-center gap-2">
                  <Icon className="h-4 w-4 text-brand-500" />
                  <h4 className="text-sm font-semibold text-slate-900 dark:text-white">{g.title}</h4>
                </div>
                <p className="mt-1 flex-1 text-xs text-slate-500 dark:text-slate-400">{g.description}</p>
                <button
                  className="btn-secondary mt-3 w-full"
                  onClick={() => preview(g.kind, g.needsLicense)}
                  disabled={planning !== null}
                >
                  {planning === g.kind ? <Spinner /> : <FileText className="h-4 w-4" />}
                  Preview
                </button>
              </div>
            );
          })}
        </div>
      </section>

      <section className="card p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="flex items-center gap-2 text-base font-semibold text-slate-900 dark:text-white">
            <GitBranch className="h-4 w-4" /> Git
            {git?.branch && <span className="chip bg-brand-50 text-brand-700 dark:bg-brand-500/15 dark:text-brand-200">{git.branch}</span>}
          </h3>
          <button className="btn-ghost text-xs" onClick={() => reloadAll()} disabled={busy !== null}>
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
        </div>

        <ErrorBanner message={gitError} onDismiss={() => setGitError(null)} />

        {gitLoading && !git ? (
          <div className="mt-3 flex items-center gap-2 text-sm text-slate-500"><Spinner /> Checking repository…</div>
        ) : git && !git.git_installed ? (
          <p className="mt-3 rounded-xl bg-rose-50 p-3 text-sm text-rose-700 dark:bg-rose-500/10 dark:text-rose-300">
            Git was not found on this computer. Install Git for Windows and make sure <span className="mono">git</span> is on your PATH, then refresh.
          </p>
        ) : git && !git.is_repo ? (
          <form onSubmit={initGit} className="mt-3 space-y-3">
            <p className="text-sm text-slate-600 dark:text-slate-300">
              This folder is not a Git repository yet. Initialize it to track changes and protect commits with the Security Guardian.
            </p>
            <div className="flex flex-wrap items-end gap-3">
              <label className="block">
                <span className="label">Default branch</span>
                <input className="field w-44" value={branch} onChange={(e) => setBranch(e.target.value)} placeholder="main" />
              </label>
              <button className="btn-primary" type="submit" disabled={busy !== null}>
                {busy === 'init' ? <Spinner /> : <GitBranch className="h-4 w-4" />}
                Initialize repository
              </button>
            </div>
          </form>
        ) : git ? (
          <div className="mt-3 space-y-4">
            {!git.user.configured && (
              <form onSubmit={saveUser} className="rounded-xl border border-amber-300 bg-amber-50 p-3 dark:border-amber-500/40 dark:bg-amber-500/10">
                <p className="flex items-center gap-2 text-sm font-medium text-amber-900 dark:text-amber-200">
                  <Info className="h-4 w-4" /> Git author is not set for this repository — commits need a name and email.
                </p>
                <div className="mt-2 flex flex-wrap items-end gap-3">
                  <label className="block">
                    <span className="label">Name</span>
                    <input className="field w-40" value={userName} onChange={(e) => setUserName(e.target.value)} required />
                  </label>
                  <label className="block">
                    <span className="label">Email</span>
                    <input className="field w-56" type="email" value={userEmail} onChange={(e) => setUserEmail(e.target.value)} required />
                  </label>
                  <button className="btn-secondary" type="submit" disabled={busy !== null}>
                    {busy === 'user' ? <Spinner /> : <CheckCircle2 className="h-4 w-4" />} Save author
                  </button>
                </div>
                <p className="mt-1.5 text-xs text-amber-800/80 dark:text-amber-300/80">Saved to this repository's local Git config only.</p>
              </form>
            )}

            <div className="grid gap-3 lg:grid-cols-3">
              <div className="rounded-xl border border-slate-200 p-3 dark:border-slate-800">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">Staged ({git.staged.length})</p>
                <FileList files={git.staged} empty="Nothing staged yet." />
              </div>
              <div className="rounded-xl border border-slate-200 p-3 dark:border-slate-800">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">Changed ({git.unstaged.length})</p>
                <FileList files={git.unstaged} empty="No modified files." />
              </div>
              <div className="rounded-xl border border-slate-200 p-3 dark:border-slate-800">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">Untracked ({git.untracked.length})</p>
                <FileList files={git.untracked} empty="No untracked files." />
              </div>
            </div>

            {blocked ? (
              <div className="rounded-xl border border-rose-300 bg-rose-50 p-3 dark:border-rose-500/40 dark:bg-rose-500/10">
                <p className="flex items-center gap-2 text-sm font-semibold text-rose-800 dark:text-rose-300">
                  <ShieldAlert className="h-4 w-4" /> {blockedTitle}
                </p>
                <p className="mt-1 text-sm text-rose-700 dark:text-rose-300">
                  {blocked.message} Rotate or remove the exposed credentials first. Only bypass with a written reason if you are certain — the bypass is recorded in the activity log.
                </p>
                <div className="mt-3 space-y-2">
                  {blocked.findings.map((f, i) => (
                    <FindingCard key={`${f.rule_id}-${f.file_path}-${f.line}-${i}`} finding={f} defaultOpen={i === 0} />
                  ))}
                </div>
                <div className="mt-3 flex flex-wrap items-end gap-2">
                  <label className="block min-w-[220px] flex-1">
                    <span className="label">Reason for bypass (required, recorded in audit log)</span>
                    <input className="field" value={bypassReason} onChange={(e) => setBypassReason(e.target.value)} placeholder="e.g. Test fixture, credential already revoked" />
                  </label>
                  <button className="btn-danger" onClick={runBypass} disabled={busy !== null || !bypassReason.trim()}>
                    {busy ? <Spinner /> : <ShieldAlert className="h-4 w-4" />} {bypassLabel}
                  </button>
                  <button className="btn-ghost" onClick={() => setBlocked(null)} disabled={busy !== null}>
                    Cancel
                  </button>
                </div>
              </div>
            ) : null}

            <form onSubmit={(e) => doCommit(e)} className="rounded-xl border border-slate-200 p-3 dark:border-slate-800">
              <p className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
                <GitCommitHorizontal className="h-4 w-4" /> Commit changes
              </p>
              <div className="mt-2 space-y-2">
                <textarea
                  className="field min-h-[70px]"
                  value={commitMessage}
                  onChange={(e) => setCommitMessage(e.target.value)}
                  placeholder="Describe what changed…"
                  maxLength={2000}
                />
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <label className="inline-flex items-center gap-2 text-sm text-slate-600 dark:text-slate-300">
                    <input type="checkbox" className="h-4 w-4 accent-brand-600" checked={includeAll} onChange={(e) => setIncludeAll(e.target.checked)} />
                    Stage all changes first
                  </label>
                  <button className="btn-primary" type="submit" disabled={busy !== null || !commitMessage.trim()}>
                    {busy === 'commit' ? <Spinner /> : <GitCommitHorizontal className="h-4 w-4" />}
                    Commit
                  </button>
                </div>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  Files are scanned for secrets before every commit. Exposed credentials block the commit unless you bypass with a reason.
                </p>
              </div>
            </form>

            <div className="rounded-xl border border-slate-200 p-3 dark:border-slate-800">
              <p className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
                <Upload className="h-4 w-4" /> Push to remote
              </p>
              {git.remotes.length === 0 ? (
                <p className="mt-2 text-sm text-slate-500 dark:text-slate-400">
                  No remote configured. Publish to GitHub below, or add a remote with <span className="mono">git remote add origin &lt;url&gt;</span>.
                </p>
              ) : (
                <>
                  <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
                    {git.remotes.map((r) => (
                      <span key={r.name} className="mr-3 inline-block">
                        <span className="font-semibold text-slate-700 dark:text-slate-200">{r.name}</span> {r.url}
                      </span>
                    ))}
                  </p>
                  <div className="mt-2 flex flex-wrap items-end gap-3">
                    <label className="block">
                      <span className="label">Remote</span>
                      <input className="field w-32" value={remote} onChange={(e) => setRemote(e.target.value)} />
                    </label>
                    <label className="block">
                      <span className="label">Branch</span>
                      <input className="field w-40" value={pushBranch} onChange={(e) => setPushBranch(e.target.value)} />
                    </label>
                    <button className="btn-primary" onClick={() => doPush(false)} disabled={busy !== null || !git.has_commits}>
                      {busy === 'push' ? <Spinner /> : <Upload className="h-4 w-4" />} Push
                    </button>
                  </div>
                  <p className="mt-1.5 text-xs text-slate-500 dark:text-slate-400">
                    {git.upstream
                      ? `Tracking ${git.upstream} · ${git.commits_ahead} commit(s) ahead.`
                      : 'No upstream branch yet — the first push sets it.'}
                    {!git.has_commits && ' Commit something first.'}
                  </p>
                </>
              )}
            </div>

            <div>
              <p className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">Recent commits</p>
              {git.recent_commits.length === 0 ? (
                <p className="text-sm text-slate-500 dark:text-slate-400">No commits yet.</p>
              ) : (
                <ul className="divide-y divide-slate-100 rounded-xl border border-slate-200 dark:divide-slate-800 dark:border-slate-800">
                  {git.recent_commits.map((c) => (
                    <li key={c.sha} className="flex items-start gap-3 px-3 py-2 text-sm">
                      <span className="mono chip bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300">{shortSha(c.sha)}</span>
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-slate-800 dark:text-slate-100">{c.subject}</p>
                        <p className="text-xs text-slate-500 dark:text-slate-400">{c.author} · {formatDateTime(c.date)}</p>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        ) : null}
      </section>

      <section className="card p-4">
        <h3 className="flex items-center gap-2 text-base font-semibold text-slate-900 dark:text-white">
          <CloudUpload className="h-4 w-4" /> Publish to GitHub
        </h3>
        {project.github_full_name && (
          <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">
            Already published as{' '}
            {project.github_html_url ? (
              <a className="font-semibold text-brand-600 underline dark:text-brand-300" href={project.github_html_url} target="_blank" rel="noreferrer">
                {project.github_full_name}
              </a>
            ) : (
              <span className="font-semibold">{project.github_full_name}</span>
            )}
            {project.github_visibility ? ` (${project.github_visibility})` : ''}.
          </p>
        )}
        {published && (
          <p className="mt-2 rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-800 dark:bg-emerald-500/10 dark:text-emerald-300">
            Repository created:{' '}
            <a className="font-semibold underline" href={published.html_url} target="_blank" rel="noreferrer">
              {published.full_name}
            </a>
          </p>
        )}
        {publishError && (
          <div role="alert" className="mt-3 rounded-xl border border-rose-300 bg-rose-50 p-3 text-sm text-rose-950 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-100">
            <p className="font-semibold">GitHub needs another permission</p>
            <p className="mt-1 text-xs leading-5">{publishError}</p>
            <Link to="/settings#github-connection" className="mt-2 inline-flex text-xs font-semibold underline">Review sign-in and token permissions</Link>
          </div>
        )}

        {gh && !gh.authenticated ? (
          <div className="mt-3 rounded-xl border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-500/40 dark:bg-amber-500/10 dark:text-amber-200">
            <p className="font-medium">GitHub is not connected.</p>
            <p className="mt-1">{gh.message ?? 'Connect a GitHub token to publish repositories.'}</p>
            <p className="mt-1 text-xs">
              On Windows, run <span className="mono">gh auth login</span> once, or save a token as <span className="mono">REPOPILOT_GITHUB_TOKEN</span> in <span className="mono">backend/.env</span>.
            </p>
            <Link to="/settings#github-connection" className="mt-2 inline-flex text-xs font-semibold underline">Open GitHub sign-in and permission steps</Link>
          </div>
        ) : (
          <form onSubmit={(e) => doPublish(e)} className="mt-3 space-y-3">
            {gh?.authenticated && (
              <p className="flex items-center gap-1.5 text-xs text-emerald-700 dark:text-emerald-400">
                <CheckCircle2 className="h-3.5 w-3.5" /> Connected as {gh.account}
              </p>
            )}
            <div className="rounded-xl border border-brand-200 bg-brand-50/70 px-3 py-2.5 text-xs leading-5 text-brand-950 dark:border-brand-500/20 dark:bg-brand-500/10 dark:text-brand-100">
              <strong>Before you publish:</strong> a fine-grained token needs <strong>Repository creation: Read and write</strong> to create this repo and <strong>Contents: Read and write</strong> to push project files. For an existing repo, include it under Repository access. GitHub CLI sign-in requests its broader <span className="mono">repo</span> access.
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="block">
                <span className="label">Repository name</span>
                <input className="field" value={repoName} onChange={(e) => setRepoName(e.target.value)} required maxLength={100} />
              </label>
              <label className="block">
                <span className="label">Visibility</span>
                <select className="field" value={visibility} onChange={(e) => setVisibility(e.target.value as 'private' | 'public')}>
                  <option value="private">Private (recommended)</option>
                  <option value="public">Public</option>
                </select>
              </label>
            </div>
            <label className="block">
              <span className="label">Description (optional)</span>
              <input className="field" value={ghDescription} onChange={(e) => setGhDescription(e.target.value)} maxLength={350} />
            </label>
            <div className="rounded-xl border border-slate-200 p-3 text-sm dark:border-slate-800">
              <p className="font-medium text-slate-800 dark:text-slate-100">Publishing will:</p>
              <ul className="mt-1 list-disc space-y-0.5 pl-5 text-slate-600 dark:text-slate-300">
                <li>Create the {visibility} repository <span className="mono">{repoName || '…'}</span> on your GitHub account</li>
                <li>Initialize Git and commit the project on branch <span className="mono">{git?.branch || project.default_branch || 'main'}</span> if needed</li>
                <li>Scan for secrets and push only when the Security Guardian allows it</li>
              </ul>
              <label className="mt-2 flex items-start gap-2">
                <input type="checkbox" className="mt-0.5 h-4 w-4 accent-brand-600" checked={approvePublish} onChange={(e) => setApprovePublish(e.target.checked)} />
                <span className="text-xs text-slate-600 dark:text-slate-300">I approve creating this repository on GitHub and pushing this project to it. This cannot be undone from RepoPilot.</span>
              </label>
            </div>
            <button className="btn-primary" type="submit" disabled={busy !== null || !approvePublish || !repoName.trim()}>
              {busy === 'publish' ? <Spinner /> : <CloudUpload className="h-4 w-4" />} Publish repository
            </button>
          </form>
        )}
      </section>
    </div>
  );
}

function FileList({ files, empty }: { files: string[]; empty: string }) {
  if (files.length === 0) return <p className="mt-1.5 text-xs text-slate-500 dark:text-slate-400">{empty}</p>;
  const shown = files.slice(0, 12);
  return (
    <ul className="mt-1.5 space-y-0.5">
      {shown.map((f) => (
        <li key={f} className="mono truncate text-xs text-slate-700 dark:text-slate-300" title={f}>{f}</li>
      ))}
      {files.length > shown.length && <li className="text-xs text-slate-500">…and {files.length - shown.length} more</li>}
    </ul>
  );
}
