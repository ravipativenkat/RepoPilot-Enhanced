import { useCallback, useEffect, useState } from 'react';
import { CheckCircle2, Database, Download, ExternalLink, FileText, Github, KeyRound, LockKeyhole, LogOut, RefreshCw, Save, ShieldCheck, Terminal, XCircle } from 'lucide-react';
import { api, errorMessage } from '../lib/api';
import { formatBytes, formatDateTime, MODE_LABELS } from '../lib/format';
import type { GitHubStatus, SettingsView, SettingsValues, ToolsStatus } from '../lib/types';
import { Chip, ErrorBanner, LoadingBlock, PageHeader, Spinner, useToast } from '../components/ui';

export default function SettingsPage() {
  const toast = useToast();
  const [settings, setSettings] = useState<SettingsView | null>(null);
  const [values, setValues] = useState<SettingsValues | null>(null);
  const [tools, setTools] = useState<ToolsStatus | null>(null);
  const [github, setGithub] = useState<GitHubStatus | null>(null);
  const [githubLoading, setGithubLoading] = useState(false);
  const [githubToken, setGithubToken] = useState('');
  const [backups, setBackups] = useState<{ file: string; size_bytes: number; modified_at: string }[]>([]);
  const [logs, setLogs] = useState<string[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      const [settingsData, toolsData, backupData, logData, githubData] = await Promise.all([
        api.get<SettingsView>('/settings'),
        api.get<ToolsStatus>('/system/tools'),
        api.get<{ backups: { file: string; size_bytes: number; modified_at: string }[] }>('/system/backups'),
        api.get<{ lines: string[] }>('/system/logs?lines=80'),
        api.get<GitHubStatus>('/github/status'),
      ]);
      setSettings(settingsData);
      setValues(settingsData.values);
      setTools(toolsData);
      setBackups(backupData.backups);
      setLogs(logData.lines);
      setGithub(githubData);
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    const targetId = window.location.hash.slice(1);
    if (!loading && ['github-connection', 'github-cli', 'github-token-field'].includes(targetId)) {
      window.setTimeout(() => document.getElementById(targetId)?.scrollIntoView({ behavior: 'smooth', block: 'center' }), 0);
    }
  }, [loading]);

  async function saveSettings() {
    if (!values) return;
    setBusy('save');
    try {
      const result = await api.put<{ values: SettingsValues }>('/settings', {
        operating_mode: values.operating_mode,
        default_branch: values.default_branch,
        default_repository_visibility: values.default_repository_visibility,
        git_executable: values.git_executable,
      });
      setValues(result.values);
      toast('success', 'Settings saved.');
      const toolsData = await api.get<ToolsStatus>('/system/tools');
      setTools(toolsData);
    } catch (err) {
      toast('error', errorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  async function checkGithub() {
    setGithubLoading(true);
    try {
      setGithub(await api.get<GitHubStatus>('/github/status'));
      window.dispatchEvent(new Event('repopilot:github-status-changed'));
    } catch (err) {
      toast('error', errorMessage(err));
    } finally {
      setGithubLoading(false);
    }
  }

  async function connectGithubToken() {
    const token = githubToken.trim();
    if (!token) return;
    setGithubLoading(true);
    try {
      await api.post<GitHubStatus>('/github/connect/token', { token });
      const status = await api.post<GitHubStatus>('/github/activate');
      setGithub(status);
      window.dispatchEvent(new Event('repopilot:github-status-changed'));
      setGithubToken('');
      toast('success', `Connected to GitHub as ${status.account ?? 'your account'}.`);
    } catch (err) {
      window.dispatchEvent(new Event('repopilot:github-status-changed'));
      toast('error', errorMessage(err));
    }
    finally { setGithubLoading(false); }
  }

  async function connectGithubCli() {
    setGithubLoading(true);
    try {
      const result = await api.post<{ started: boolean; message: string }>('/github/connect/cli');
      toast('info', result.message);
    } catch (err) { toast('error', errorMessage(err)); }
    finally { setGithubLoading(false); }
  }

  async function logoutGithubProfile() {
    setGithubLoading(true);
    try {
      const status = await api.post<GitHubStatus>('/github/disconnect');
      setGithub(status);
      window.dispatchEvent(new Event('repopilot:github-status-changed'));
      toast('info', 'Logged out of this RepoPilot profile. Its local projects are saved and hidden until you sign in again.');
    } catch (err) { toast('error', errorMessage(err)); }
    finally { setGithubLoading(false); }
  }

  async function createBackup() {
    setBusy('backup');
    try {
      const result = await api.post<{ file: string }>('/system/backup');
      toast('success', `Backup created: ${result.file}`);
      const backupData = await api.get<{ backups: { file: string; size_bytes: number; modified_at: string }[] }>('/system/backups');
      setBackups(backupData.backups);
    } catch (err) {
      toast('error', errorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  async function exportData() {
    setBusy('export');
    try {
      const data = await api.get<Record<string, unknown>>('/system/export');
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `repopilot-export-${new Date().toISOString().slice(0, 10)}.json`;
      link.click();
      URL.revokeObjectURL(url);
      toast('success', 'Export downloaded.');
    } catch (err) {
      toast('error', errorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  async function refreshLogs() {
    try {
      const data = await api.get<{ lines: string[] }>('/system/logs?lines=80');
      setLogs(data.lines);
    } catch (err) {
      toast('error', errorMessage(err));
    }
  }

  if (loading) return <LoadingBlock label="Loading settings…" />;
  if (!settings || !values) return <ErrorBanner message={error ?? 'Could not load settings.'} />;

  return (
    <div>
      <PageHeader title="Settings" subtitle="Operating mode, Git defaults, tools and local data controls." />
      <ErrorBanner message={error} />

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="card p-5">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Operating mode</h2>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">Controls how much confirmation RepoPilot asks for. Security blocks always apply.</p>
          <div className="mt-3 space-y-2">
            {settings.operating_modes.map((mode) => (
              <label
                key={mode}
                className={`flex cursor-pointer items-start gap-3 rounded-xl border p-3 transition ${
                  values.operating_mode === mode
                    ? 'border-brand-500 bg-brand-50/60 dark:border-brand-400 dark:bg-brand-500/10'
                    : 'border-slate-200 hover:border-slate-300 dark:border-slate-800 dark:hover:border-slate-700'
                }`}
              >
                <input
                  type="radio"
                  name="operating_mode"
                  className="mt-1 accent-brand-600"
                  checked={values.operating_mode === mode}
                  onChange={() => setValues({ ...values, operating_mode: mode })}
                />
                <span>
                  <span className="block text-sm font-semibold text-slate-900 dark:text-white">{MODE_LABELS[mode]?.label ?? mode}</span>
                  <span className="mt-0.5 block text-xs text-slate-500 dark:text-slate-400">{MODE_LABELS[mode]?.description}</span>
                </span>
              </label>
            ))}
          </div>

          <div className="mt-5 grid gap-3 sm:grid-cols-2">
            <div>
              <label className="label" htmlFor="default-branch">Default branch</label>
              <input id="default-branch" className="field" value={values.default_branch} onChange={(e) => setValues({ ...values, default_branch: e.target.value })} />
            </div>
            <div>
              <label className="label" htmlFor="default-visibility">Default repository visibility</label>
              <select id="default-visibility" className="field" value={values.default_repository_visibility} onChange={(e) => setValues({ ...values, default_repository_visibility: e.target.value })}>
                <option value="private">Private (recommended)</option>
                <option value="public">Public</option>
              </select>
            </div>
            <div className="sm:col-span-2">
              <label className="label" htmlFor="git-executable">Git executable</label>
              <input id="git-executable" className="field" value={values.git_executable} onChange={(e) => setValues({ ...values, git_executable: e.target.value })} />
              <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">Usually <span className="mono">git</span>. Change it if Git is installed in a custom location.</p>
            </div>
          </div>
          <button className="btn-primary mt-4" onClick={saveSettings} disabled={busy !== null}>
            {busy === 'save' ? <Spinner /> : <Save className="h-4 w-4" />} Save settings
          </button>
        </section>

        <div className="space-y-6">
          <section className="card p-5">
            <div className="flex items-center justify-between">
              <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
                <Terminal className="h-4 w-4 text-brand-500" /> Tools on this computer
              </h2>
              <button className="btn-secondary !px-2.5 !py-1.5 text-xs" onClick={load}>
                <RefreshCw className="h-3.5 w-3.5" /> Recheck
              </button>
            </div>
            {tools && (
              <ul className="mt-3 space-y-2 text-sm">
                <ToolRow name="Git" ok={tools.git.installed} detail={tools.git.version ?? `Not found (${tools.git.executable})`} required />
                <ToolRow name="GitHub CLI (gh)" ok={tools.gh.installed} detail={tools.gh.installed ? 'Installed' : 'Optional — used for GitHub sign-in'} />
                <ToolRow name="Gitleaks" ok={tools.gitleaks.installed} detail={tools.gitleaks.installed ? tools.gitleaks.version ?? 'Installed' : 'Optional — built-in scanner is always active'} />
                <ToolRow name="Ruff" ok={tools.ruff.installed} detail={tools.ruff.installed ? 'Installed' : 'Optional — used in later phases'} />
                <ToolRow name="ESLint" ok={tools.eslint.installed} detail={tools.eslint.installed ? 'Installed' : 'Optional — used in later phases'} />
              </ul>
            )}
          </section>

          <section id="github-connection" className="card scroll-mt-6 p-5">
            <div className="flex items-center justify-between">
              <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
                <Github className="h-4 w-4 text-brand-500" /> Profile & GitHub connection
              </h2>
              <button className="btn-secondary !px-2.5 !py-1.5 text-xs" onClick={checkGithub} disabled={githubLoading}>
                {githubLoading ? <Spinner className="h-3.5 w-3.5" /> : <RefreshCw className="h-3.5 w-3.5" />} Check status
              </button>
            </div>
            <div className="mt-3 rounded-xl border border-slate-200 bg-slate-50/80 p-3 dark:border-slate-800 dark:bg-slate-950/60">
              <div className="flex flex-wrap items-center gap-2">
                <Chip tone={github?.authenticated ? 'emerald' : 'amber'}>{github?.authenticated ? 'Connected' : 'Not connected'}</Chip>
                {github?.account && <span className="font-semibold text-slate-800 dark:text-slate-100">@{github.account}</span>}
                {github?.token_source && <span className="text-xs text-slate-400">via {github.token_source === 'gh-cli' ? 'GitHub CLI' : github.token_source === 'session' ? 'temporary session token' : 'environment token'}</span>}
                {github?.profile_active && <button className="btn-ghost ml-auto !px-2 !py-1 text-xs text-rose-700 dark:text-rose-300" onClick={logoutGithubProfile} disabled={githubLoading}>{githubLoading ? <Spinner className="h-3.5 w-3.5" /> : <LogOut className="h-3.5 w-3.5" />} Log out</button>}
              </div>
              {github?.message && <p className="mt-2 text-xs leading-5 text-slate-500 dark:text-slate-400">{github.message}</p>}
            </div>

            <div className="mt-3 rounded-xl border border-amber-300 bg-amber-50/80 p-3 dark:border-amber-500/30 dark:bg-amber-500/10">
              <div className="flex items-center gap-2 text-sm font-semibold text-amber-950 dark:text-amber-100"><LockKeyhole className="h-4 w-4" /> What this sign-in protects</div>
              <p className="mt-1 text-xs leading-5 text-amber-900/90 dark:text-amber-100/80">
                Your local workspace is tied to the signed-in GitHub profile. Logging out hides its projects without deleting them. This is still a local desktop profile, not a public multi-user service; anyone with access to this computer can open the local app.
              </p>
            </div>

            <div className="mt-3 rounded-xl border border-brand-200 bg-brand-50/70 p-3 dark:border-brand-500/20 dark:bg-brand-500/10">
              <div className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white"><ShieldCheck className="h-4 w-4 text-brand-600 dark:text-brand-300" /> Permissions to grant before connecting</div>
              <p className="mt-1 text-xs leading-5 text-slate-600 dark:text-slate-300">A successful sign-in only verifies your identity. GitHub checks these permissions when you publish, push, or open a pull request.</p>
              <ul className="mt-2 space-y-1.5 text-xs leading-5 text-slate-700 dark:text-slate-200">
                <li><strong>Push to an existing repository:</strong> fine-grained token → Contents: <strong>Read and write</strong>; include that repository under Repository access.</li>
                <li><strong>Create and push to a new repository:</strong> Repository creation: <strong>Read and write</strong> plus Contents: <strong>Read and write</strong>. Administration: Read and write also works but grants broader access.</li>
                <li><strong>Create pull requests:</strong> Pull requests: <strong>Read and write</strong>. Metadata: Read is required and GitHub selects it automatically.</li>
              </ul>
              <p className="mt-2 text-xs leading-5 text-slate-600 dark:text-slate-300">GitHub CLI sign-in uses GitHub CLI’s broad <span className="mono">repo</span> access. Choose a fine-grained token if you want to limit access to selected repositories.</p>
              <a className="mt-2 inline-flex items-center gap-1 text-xs font-semibold text-brand-700 underline dark:text-brand-300" href="https://docs.github.com/en/rest/repos/repos#create-a-repository-for-the-authenticated-user" target="_blank" rel="noreferrer">GitHub permission details <ExternalLink className="h-3 w-3" /></a>
            </div>

            <div className="mt-4 grid gap-3 md:grid-cols-2">
              <div id="github-cli" className="scroll-mt-6 rounded-xl border border-slate-200 p-4 dark:border-slate-800">
                <div className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white"><Github className="h-4 w-4" /> Sign in with GitHub CLI</div>
                <p className="mt-1.5 text-xs leading-5 text-slate-500 dark:text-slate-400">Uses GitHub’s official browser device flow and requests the CLI’s broad <span className="mono">repo</span> access. Review and approve GitHub CLI’s access request in the browser. RepoPilot does not receive or store the CLI credential.</p>
                <button className="btn-secondary mt-3 w-full" onClick={connectGithubCli} disabled={githubLoading || !tools?.gh.installed}>{githubLoading ? <Spinner /> : <ExternalLink className="h-4 w-4" />} {tools?.gh.installed ? 'Connect with GitHub CLI' : 'Install GitHub CLI first'}</button>
                {!tools?.gh.installed && <p className="mt-2 text-[11px] text-slate-400">Install the official GitHub CLI, then select Recheck in Tools on this computer.</p>}
              </div>
              <div className="rounded-xl border border-slate-200 p-4 dark:border-slate-800">
                <div className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white"><KeyRound className="h-4 w-4" /> Connect with a token</div>
                <p className="mt-1.5 text-xs leading-5 text-slate-500 dark:text-slate-400">Paste a fine-grained GitHub token with the permissions above. It is verified with GitHub and held in memory only until the backend stops. The token is used for GitHub API calls and HTTPS pushes.</p>
                <label className="label mt-3" htmlFor="github-token-field">Personal access token</label>
                <input id="github-token-field" className="field mono" type="password" autoComplete="off" spellCheck={false} value={githubToken} onChange={(event) => setGithubToken(event.target.value)} placeholder="github_pat_…" />
                <div className="mt-3 flex flex-wrap items-center gap-2">
                  <button className="btn-primary" onClick={connectGithubToken} disabled={githubLoading || !githubToken.trim()}>{githubLoading ? <Spinner /> : <KeyRound className="h-4 w-4" />} Verify & connect</button>
                  <a className="btn-ghost text-xs" href="https://github.com/settings/personal-access-tokens" target="_blank" rel="noreferrer">Create token <ExternalLink className="h-3.5 w-3.5" /></a>
                </div>
              </div>
            </div>
            <p className="mt-3 text-[11px] leading-5 text-slate-500 dark:text-slate-400">Token values are never written to the database, logs or repository files. A permission error will name the permission GitHub says is missing and where it is used.</p>
          </section>
        </div>

        <section className="card p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
            <Database className="h-4 w-4 text-brand-500" /> Data & backups
          </h2>
            <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            RepoPilot stores this profile's data locally in <span className="mono break-all">{settings.data_dir}</span>. Your project files stay where they are.
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            <button className="btn-primary" onClick={createBackup} disabled={busy !== null}>
              {busy === 'backup' ? <Spinner /> : <Database className="h-4 w-4" />} Create backup
            </button>
            <button className="btn-secondary" onClick={exportData} disabled={busy !== null}>
              {busy === 'export' ? <Spinner /> : <Download className="h-4 w-4" />} Export data (JSON)
            </button>
          </div>
          {backups.length > 0 && (
            <ul className="mt-3 divide-y divide-slate-100 text-sm dark:divide-slate-800">
              {backups.slice(0, 5).map((backup) => (
                <li key={backup.file} className="flex items-center justify-between gap-2 py-2">
                  <span className="mono truncate text-xs text-slate-700 dark:text-slate-200">{backup.file}</span>
                  <span className="whitespace-nowrap text-xs text-slate-400">{formatBytes(backup.size_bytes)} · {formatDateTime(backup.modified_at)}</span>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="card p-5">
          <div className="flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
              <FileText className="h-4 w-4 text-brand-500" /> Profile activity log
            </h2>
            <button className="btn-secondary !px-2.5 !py-1.5 text-xs" onClick={refreshLogs}>
              <RefreshCw className="h-3.5 w-3.5" /> Refresh
            </button>
          </div>
          <div className="mt-3 max-h-64 overflow-auto rounded-xl bg-slate-950 p-3 text-slate-200">
            {logs && logs.length > 0 ? (
              <pre className="mono whitespace-pre-wrap break-all text-[11.5px] leading-5">{logs.join('\n')}</pre>
            ) : (
              <p className="text-xs text-slate-400">No log lines yet.</p>
            )}
          </div>
          <div className="mt-4 rounded-xl bg-slate-50 p-3 text-xs text-slate-500 dark:bg-slate-950/60 dark:text-slate-400">
            <div className="mb-1 font-semibold text-slate-700 dark:text-slate-200">Local-only protection</div>
            <div>Backend accepts only localhost requests, requires the web client header on changes and allows origins: {settings.allowed_origins.join(', ')}.</div>
            <div className="mt-1">API token required: {settings.api_token_required ? 'yes' : 'no (set REPOPILOT_API_TOKEN to enable)'}</div>
          </div>
        </section>
      </div>
    </div>
  );
}

function ToolRow({ name, ok, detail, required = false }: { name: string; ok: boolean; detail: string; required?: boolean }) {
  return (
    <li className="flex items-center gap-2.5">
      {ok ? <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-500" /> : <XCircle className={`h-4 w-4 shrink-0 ${required ? 'text-rose-500' : 'text-slate-400'}`} />}
      <span className="w-32 shrink-0 font-medium text-slate-800 dark:text-slate-100">{name}</span>
      <span className="min-w-0 flex-1 truncate text-xs text-slate-500 dark:text-slate-400" title={detail}>{detail}</span>
      {required && !ok && <span className="chip bg-rose-100 text-rose-700 dark:bg-rose-500/15 dark:text-rose-300">Required</span>}
    </li>
  );
}
