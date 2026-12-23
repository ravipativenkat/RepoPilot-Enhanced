import { useEffect, useState } from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import {
  Activity,
  Compass,
  FileBarChart,
  FolderGit2,
  GitBranch,
  HeartPulse,
  LayoutDashboard,
  ListChecks,
  Menu,
  Moon,
  Settings,
  ShieldCheck,
  Sun,
  Users,
  X,
} from 'lucide-react';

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
        <div className="hidden h-14 items-center justify-between border-b border-slate-200/70 bg-white/65 px-8 backdrop-blur-xl dark:border-slate-800/70 dark:bg-slate-900/60 lg:flex">
          <div className="text-xs font-medium text-slate-500 dark:text-slate-400">Developer control room <span className="mx-2 text-slate-300 dark:text-slate-700">/</span> Local projects</div>
          <div className="flex items-center gap-2 rounded-full border border-emerald-200/70 bg-emerald-50/80 px-3 py-1.5 text-[11px] font-semibold text-emerald-700 dark:border-emerald-500/20 dark:bg-emerald-500/10 dark:text-emerald-300"><span className="h-1.5 w-1.5 rounded-full bg-emerald-500 shadow-[0_0_10px_rgba(16,185,129,.7)]" /> Running locally</div>
        </div>
        {/* Mobile top bar */}
        <header className="sticky top-0 z-20 flex items-center gap-3 border-b border-slate-200 bg-white/85 px-4 py-3 backdrop-blur dark:border-slate-800 dark:bg-slate-900/85 lg:hidden">
          <button className="btn-ghost !p-2" onClick={() => setDrawerOpen(true)} aria-label="Open menu">
            <Menu className="h-5 w-5" />
          </button>
          {brand}
          <button className="btn-ghost ml-auto !p-2" onClick={toggle} aria-label="Toggle theme">
            {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </button>
        </header>

        <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
          <Outlet />
        </main>
        <footer className="px-4 pb-6 text-center text-xs text-slate-400 dark:text-slate-500 sm:px-6">
          RepoPilot runs locally. Project scans and workspace data stay on this computer; GitHub actions use the account you connect.
        </footer>
      </div>
    </div>
  );
}
