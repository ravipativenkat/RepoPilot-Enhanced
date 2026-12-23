import { useCallback, useEffect, useState } from 'react';
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import {
  Activity,
  Compass,
  FileBarChart,
  FolderGit2,
  GitBranch,
  Github,
  KeyRound,
  HeartPulse,
  LayoutDashboard,
  ListChecks,
  LogOut,
  Menu,
  Moon,
  Settings,
  ShieldCheck,
  Sun,
  Terminal,
  Users,
  X,
} from 'lucide-react';
import { api, errorMessage } from '../lib/api';
import type { GitHubStatus } from '../lib/types';

interface NavItem {
  to: string;
  label: string;
  icon: typeof LayoutDashboard;
  badge?: string;
  end?: boolean;
}

const MAIN_NAV: NavItem[] = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/projects', label: 'My Projects', icon: FolderGit2 },
  { to: '/security', label: 'Security Center', icon: ShieldCheck },
  { to: '/health', label: 'Project Health', icon: HeartPulse },
  { to: '/activity', label: 'Activity Log', icon: Activity },
];

const BUILD_NAV: NavItem[] = [
  { to: '/branches', label: 'Branches & PRs', icon: GitBranch },
  { to: '/team', label: 'Team workspace', icon: Users },
  { to: '/tasks', label: 'Tasks & Kanban', icon: ListChecks },
  { to: '/reports', label: 'Reports', icon: FileBarChart },
];

function useTheme() {
  const [dark, setDark] = useState<boolean>(() => {
    const saved = localStorage.getItem('repopilot-theme');
    if (saved) return saved === 'dark';
    return window.matchMedia?.('(prefers-color-scheme: dark)').matches ?? false;
  });
  useEffect(() => {
    document.documentElement.classList.toggle('dark', dark);
    localStorage.setItem('repopilot-theme', dark ? 'dark' : 'light');
  }, [dark]);
  return { dark, toggle: () => setDark((value) => !value) };
}

function NavList({ items, onNavigate }: { items: NavItem[]; onNavigate: () => void }) {
  return (
    <nav className="space-y-1">
      {items.map(({ to, label, icon: Icon, badge, end }) => (
        <NavLink
          key={to}
          to={to}
          end={end}
          onClick={onNavigate}
          className={({ isActive }) =>
            `group flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium transition ${
              isActive
                ? 'bg-brand-600 text-white shadow-sm shadow-brand-900/20'
                : 'text-slate-600 hover:bg-slate-200/70 dark:text-slate-300 dark:hover:bg-slate-800'
            }`
          }
        >
          <Icon className="h-[18px] w-[18px] shrink-0" />
          <span className="flex-1 truncate">{label}</span>
          {badge && (
            <span className="rounded-md bg-slate-200 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-slate-500 dark:bg-slate-800 dark:text-slate-400">
              {badge}
            </span>
          )}
        </NavLink>
      ))}
    </nav>
  );
}

export default function Layout() {
  const { dark, toggle } = useTheme();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [accountOpen, setAccountOpen] = useState(false);
  const [github, setGithub] = useState<GitHubStatus | null>(null);
  const [profileStatusReady, setProfileStatusReady] = useState(false);
  const [profileBusy, setProfileBusy] = useState(false);
  const [profileToken, setProfileToken] = useState('');
  const [profileMessage, setProfileMessage] = useState('');
  const [showOtherSignIn, setShowOtherSignIn] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();

  const refreshGithub = useCallback(async () => {
    try {
      setGithub(await api.get<GitHubStatus>('/github/status'));
      setProfileMessage('');
    } catch (err) {
      setGithub(null);
      setProfileMessage(errorMessage(err));
    } finally {
      setProfileStatusReady(true);
    }
  }, []);

  useEffect(() => {
    void refreshGithub();
    window.addEventListener('repopilot:github-status-changed', refreshGithub);
    return () => {
      window.removeEventListener('repopilot:github-status-changed', refreshGithub);
    };
  }, [location.pathname, refreshGithub]);

  function openProfileSettings() {
    setAccountOpen(false);
    navigate('/settings#github-connection');
  }

  async function continueWithGithubProfile() {
    setProfileBusy(true);
    setProfileMessage('');
    try {
      const status = await api.post<GitHubStatus>('/github/activate');
      setGithub(status);
      setAccountOpen(false);
      window.dispatchEvent(new Event('repopilot:github-status-changed'));
    } catch (err) {
      setProfileMessage(errorMessage(err));
    } finally {
      setProfileBusy(false);
    }
  }

  async function signInWithToken() {
    if (!profileToken.trim()) return;
    setProfileBusy(true);
    setProfileMessage('');
    try {
      await api.post<GitHubStatus>('/github/connect/token', { token: profileToken.trim() });
      const status = await api.post<GitHubStatus>('/github/activate');
      setGithub(status);
      setProfileToken('');
      setAccountOpen(false);
      window.dispatchEvent(new Event('repopilot:github-status-changed'));
    } catch (err) {
      setProfileMessage(errorMessage(err));
    } finally {
      setProfileBusy(false);
    }
  }

  async function startGithubCliSignIn() {
    setProfileBusy(true);
    setProfileMessage('');
    try {
      const result = await api.post<{ started: boolean; message: string }>('/github/connect/cli');
      setProfileMessage(`${result.message} Then choose “Check GitHub sign-in” here.`);
    } catch (err) {
      setProfileMessage(errorMessage(err));
    } finally {
      setProfileBusy(false);
    }
  }

  async function logoutProfile() {
    setProfileBusy(true);
    try {
      const status = await api.post<GitHubStatus>('/github/disconnect');
      setGithub(status);
      setAccountOpen(false);
      setProfileMessage('Logged out. Your local projects remain saved under this GitHub profile and are hidden until you sign in again.');
      window.dispatchEvent(new Event('repopilot:github-status-changed'));
    } catch (err) {
      setProfileMessage(errorMessage(err));
    } finally {
      setProfileBusy(false);
    }
  }

  const accountPopover = accountOpen ? (
    <div role="dialog" aria-label="RepoPilot profile" className="absolute right-0 top-full z-50 mt-2 max-h-[calc(100vh-5rem)] w-[min(22rem,calc(100vw-1.5rem))] overflow-y-auto rounded-2xl border border-slate-200 bg-white p-4 text-left shadow-2xl dark:border-slate-700 dark:bg-slate-900">
      {github?.profile_active ? (
        <>
          <div className="flex items-center justify-between"><div className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">Profile</div><span className="chip bg-emerald-100 text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-300">Signed in</span></div>
          <div className="mt-2 flex items-center gap-2">
            <span className="flex h-9 w-9 items-center justify-center rounded-full bg-emerald-100 text-sm font-bold text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-300">{(github.account ?? 'G').slice(0, 1).toUpperCase()}</span>
            <div className="min-w-0"><div className="truncate text-sm font-semibold text-slate-900 dark:text-white">@{github.account ?? 'GitHub profile'}</div><div className="text-xs text-emerald-700 dark:text-emerald-300">Local workspace profile</div></div>
          </div>
          <button className="btn-secondary mt-3 w-full" onClick={openProfileSettings}>Profile settings</button>
          <button className="btn-secondary mt-2 w-full !border-rose-200 !text-rose-700 dark:!border-rose-500/30 dark:!text-rose-300" onClick={logoutProfile} disabled={profileBusy}><LogOut className="h-4 w-4" /> {profileBusy ? 'Logging out…' : 'Log out'}</button>
        </>
      ) : (
        <>
          <div className="text-sm font-semibold text-slate-900 dark:text-white">Sign in to RepoPilot</div>
          <p className="mt-1 text-xs leading-5 text-slate-500 dark:text-slate-400">Your local projects are saved separately for each GitHub profile. Logging out hides that profile's workspace; it does not delete your files.</p>
          <div className="mt-3 rounded-xl border border-brand-200 bg-brand-50/70 p-3 text-xs leading-5 text-brand-950 dark:border-brand-500/20 dark:bg-brand-500/10 dark:text-brand-100">
            <strong>Before connecting a token:</strong> Contents: Read and write for pushes; Repository creation: Read and write to create a repo; Pull requests: Read and write for PR tools. Metadata: Read is automatic. GitHub CLI requests its broader <span className="mono">repo</span> access.
          </div>
          {github?.authenticated && (
            <div className="mt-3 rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs leading-5 text-slate-600 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-300">
              A GitHub credential is available on this computer. Continue to open its local profile.
              <button className="btn-primary mt-2 w-full" onClick={continueWithGithubProfile} disabled={profileBusy}>{profileBusy ? 'Opening profile…' : 'Sign in to this profile'}</button>
              <button className="btn-ghost mt-1 w-full text-xs" onClick={() => setShowOtherSignIn((show) => !show)}>{showOtherSignIn ? 'Hide other sign-in options' : 'Sign in with a different account'}</button>
            </div>
          )}
          {(!github?.authenticated || showOtherSignIn) && (
            <div className="mt-3 space-y-2">
              <button className="btn-secondary w-full justify-start" onClick={startGithubCliSignIn} disabled={profileBusy}><Terminal className="h-4 w-4" /> Sign in with GitHub CLI</button>
              <div className="rounded-xl border border-slate-200 p-3 dark:border-slate-700">
                <label className="label" htmlFor="profile-github-token">Or use a personal access token</label>
                <input id="profile-github-token" className="field mono mt-1" type="password" autoComplete="off" spellCheck={false} value={profileToken} onChange={(event) => setProfileToken(event.target.value)} placeholder="github_pat_…" />
                <button className="btn-primary mt-2 w-full" onClick={signInWithToken} disabled={profileBusy || !profileToken.trim()}><KeyRound className="h-4 w-4" /> {profileBusy ? 'Verifying…' : 'Verify and sign in'}</button>
              </div>
              <button className="btn-ghost w-full text-xs" onClick={refreshGithub} disabled={profileBusy}>Check GitHub sign-in</button>
            </div>
          )}
          {profileMessage && <p role="status" className="mt-3 rounded-lg bg-slate-100 px-3 py-2 text-xs leading-5 text-slate-700 dark:bg-slate-800 dark:text-slate-200">{profileMessage}</p>}
          <p className="mt-3 text-[11px] leading-5 text-amber-800 dark:text-amber-200">Review required repository permissions in Settings before publishing. RepoPilot profiles on this PC are local; this is not a public multi-user service.</p>
        </>
      )}
    </div>
  ) : null;

  const brand = (
    <div className="flex items-center gap-2.5">
      <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-brand-500 to-brand-700 text-white shadow-md shadow-brand-900/25">
        <Compass className="h-5 w-5" />
      </div>
      <div className="leading-tight">
        <div className="text-[15px] font-bold tracking-tight text-slate-900 dark:text-white">RepoPilot</div>
        <div className="text-[11px] font-medium text-slate-500 dark:text-slate-400">Local developer workspace</div>
      </div>
    </div>
  );

  const sidebarContent = (onNavigate: () => void) => (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between px-4 pb-5 pt-5">
        {brand}
        <button className="btn-ghost !p-2 lg:hidden" onClick={onNavigate} aria-label="Close menu">
          <X className="h-4 w-4" />
        </button>
      </div>
      <div className="flex-1 space-y-6 overflow-y-auto px-3 pb-4">
        <NavList items={MAIN_NAV} onNavigate={onNavigate} />
        <div>
          <div className="mb-2 px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500">Build & ship</div>
          <NavList items={BUILD_NAV} onNavigate={onNavigate} />
        </div>
      </div>
      <div className="space-y-1 border-t border-slate-200 px-3 py-3 dark:border-slate-800">
        <NavList items={[{ to: '/settings', label: 'Settings', icon: Settings }]} onNavigate={onNavigate} />
        <button
          onClick={toggle}
          className="flex w-full items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium text-slate-600 transition hover:bg-slate-200/70 dark:text-slate-300 dark:hover:bg-slate-800"
        >
          {dark ? <Sun className="h-[18px] w-[18px]" /> : <Moon className="h-[18px] w-[18px]" />}
          {dark ? 'Light theme' : 'Dark theme'}
        </button>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-full">
      {/* Desktop sidebar */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 border-r border-slate-200 bg-white/80 backdrop-blur dark:border-slate-800 dark:bg-slate-900/80 lg:block">
        {sidebarContent(() => {})}
      </aside>

      {/* Mobile drawer */}
      {drawerOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-slate-950/50 backdrop-blur-sm" onClick={() => setDrawerOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-72 max-w-[85vw] bg-white shadow-2xl dark:bg-slate-900">
            {sidebarContent(() => setDrawerOpen(false))}
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col lg:pl-64">
        <div className="relative z-50 hidden h-14 items-center justify-between border-b border-slate-200/70 bg-white/65 px-8 backdrop-blur-xl dark:border-slate-800/70 dark:bg-slate-900/60 lg:flex">
          <div className="text-xs font-medium text-slate-500 dark:text-slate-400">Developer control room <span className="mx-2 text-slate-300 dark:text-slate-700">/</span> Local projects</div>
          <div className="flex items-center gap-3">
            <div className="relative">
              <button
                onClick={() => setAccountOpen((open) => !open)}
                aria-expanded={accountOpen}
                aria-label={github?.profile_active ? 'Open profile panel' : 'Sign in with GitHub'}
                title="GitHub connection for this local RepoPilot workspace"
                className="btn-secondary !px-3 !py-1.5 text-xs"
              >
                <Github className="h-4 w-4" />
                {github?.profile_active ? 'Profile' : 'Sign in with GitHub'}
              </button>
              {accountPopover}
            </div>
            <div className="flex items-center gap-2 rounded-full border border-emerald-200/70 bg-emerald-50/80 px-3 py-1.5 text-[11px] font-semibold text-emerald-700 dark:border-emerald-500/20 dark:bg-emerald-500/10 dark:text-emerald-300"><span className="h-1.5 w-1.5 rounded-full bg-emerald-500 shadow-[0_0_10px_rgba(16,185,129,.7)]" /> Running locally</div>
          </div>
        </div>
        {/* Mobile top bar */}
        <header className="sticky top-0 z-50 flex items-center gap-3 border-b border-slate-200 bg-white/85 px-4 py-3 backdrop-blur dark:border-slate-800 dark:bg-slate-900/85 lg:hidden">
          <button className="btn-ghost !p-2" onClick={() => setDrawerOpen(true)} aria-label="Open menu">
            <Menu className="h-5 w-5" />
          </button>
          {brand}
          <button className="btn-ghost ml-auto !p-2" onClick={toggle} aria-label="Toggle theme">
            {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </button>
          <div className="relative">
            <button className="btn-ghost !p-2" onClick={() => setAccountOpen((open) => !open)} aria-expanded={accountOpen} aria-label={github?.profile_active ? 'Open profile panel' : 'Sign in with GitHub'}>
              <Github className={`h-4 w-4 ${github?.profile_active ? 'text-emerald-500' : ''}`} />
            </button>
            {accountPopover}
          </div>
        </header>

        <main className="relative z-0 mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
          {!profileStatusReady ? (
            <div className="card mx-auto max-w-xl p-8 text-center text-sm text-slate-500 dark:text-slate-400">Loading your local profile…</div>
          ) : github?.profile_active ? (
            <Outlet />
          ) : (
            <section className="card mx-auto mt-8 max-w-xl p-6 text-center sm:p-8">
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-brand-100 text-brand-700 dark:bg-brand-500/15 dark:text-brand-300"><Github className="h-6 w-6" /></div>
              <h1 className="mt-4 text-2xl font-bold text-slate-900 dark:text-white">Sign in to your RepoPilot profile</h1>
              <p className="mt-2 text-sm leading-6 text-slate-600 dark:text-slate-300">Your projects stay on this computer and are stored separately for each GitHub account. Logging out hides the profile and keeps its local data safe.</p>
              <p className="mt-2 text-xs leading-5 text-slate-500 dark:text-slate-400">If this is the first sign-in after the update, the existing local workspace will be assigned to that account. Use the GitHub account that owns those projects.</p>
              {github?.authenticated ? (
                <div className="mt-5 flex flex-wrap justify-center gap-2">
                  <button className="btn-primary" onClick={continueWithGithubProfile} disabled={profileBusy}>{profileBusy ? 'Opening profile…' : 'Continue to saved profile'}</button>
                  <button className="btn-secondary" onClick={() => { setShowOtherSignIn(true); setAccountOpen(true); }}>Use another GitHub account</button>
                </div>
              ) : (
                <button className="btn-primary mt-5" onClick={() => setAccountOpen(true)}>Sign in with GitHub</button>
              )}
              {profileMessage && <p role="status" className="mt-4 rounded-xl bg-slate-100 px-3 py-2 text-xs leading-5 text-slate-700 dark:bg-slate-800 dark:text-slate-200">{profileMessage}</p>}
              <p className="mt-4 text-[11px] leading-5 text-slate-500 dark:text-slate-400">For access to an existing profile, sign in with the same GitHub account that created it. Your project files are not deleted when you log out.</p>
            </section>
          )}
        </main>
        <footer className="px-4 pb-6 text-center text-xs text-slate-400 dark:text-slate-500 sm:px-6">
          RepoPilot runs locally. Project scans and workspace data stay on this computer; GitHub actions use the account you connect.
        </footer>
      </div>
    </div>
  );
}
