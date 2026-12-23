import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Activity,
  ArrowRight,
  CheckCircle2,
  FileBarChart,
  FolderGit2,
  FolderPlus,
  GitCommitHorizontal,
  HeartPulse,
  ListChecks,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { api, errorMessage } from '../lib/api';
import { ACTION_LABELS, formatDateTime } from '../lib/format';
import type { DashboardData } from '../lib/types';
import { EmptyState, ErrorBanner, LoadingBlock, PageHeader, ScoreRing, StatusBadge } from '../components/ui';

function StatCard({
  label,
  value,
  hint,
  icon,
  tone = 'slate',
  to,
}: {
  label: string;
  value: string | number;
  hint?: string;
  icon: React.ReactNode;
  tone?: 'slate' | 'brand' | 'emerald' | 'rose' | 'amber';
  to?: string;
}) {
  const tones: Record<string, string> = {
    slate: 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300',
    brand: 'bg-brand-50 text-brand-600 dark:bg-brand-500/15 dark:text-brand-300',
    emerald: 'bg-emerald-100 text-emerald-600 dark:bg-emerald-500/15 dark:text-emerald-300',
    rose: 'bg-rose-100 text-rose-600 dark:bg-rose-500/15 dark:text-rose-300',
    amber: 'bg-amber-100 text-amber-600 dark:bg-amber-500/15 dark:text-amber-300',
  };
  const inner = (
    <>
      <div className="flex items-start justify-between gap-3">
        <div className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">{label}</div>
        <div className={`flex h-9 w-9 items-center justify-center rounded-xl ${tones[tone]}`}>{icon}</div>
      </div>
      <div className="mt-3 text-3xl font-bold tracking-tight text-slate-900 dark:text-white">{value}</div>
      {hint && <div className="mt-1 text-xs text-slate-500 dark:text-slate-400">{hint}</div>}
    </>
  );
  return to ? (
    <Link to={to} className="card block p-4 transition hover:border-brand-300 hover:shadow-md dark:hover:border-brand-500/40">
      {inner}
    </Link>
  ) : (
    <div className="card p-4">{inner}</div>
  );
}

export default function Dashboard() {
  const [data, setData] = useState<DashboardData | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .get<DashboardData>('/dashboard')
      .then(setData)
      .catch((err) => setError(errorMessage(err)));
  }, []);

  if (error) return <ErrorBanner message={error} />;
  if (!data) return <LoadingBlock label="Loading dashboard…" />;

  const securityTotal = data.security_warnings.critical + data.security_warnings.high;

  return (
    <div>
      <PageHeader
        title="Dashboard"
        subtitle="A live overview of your local projects, repository readiness and security status."
        actions={
          <Link to="/projects" className="btn-primary">
            <FolderPlus className="h-4 w-4" /> Add project
          </Link>
        }
      />

      {data.total_projects === 0 ? (
        <div className="space-y-6">
          <EmptyState icon={<Sparkles className="h-6 w-6" />} title="Welcome to RepoPilot">
            <p>Start by approving a workspace folder on this computer, then register a project inside it.</p>
          </EmptyState>
          <div className="grid gap-3 sm:grid-cols-3">
            {[
              { n: '1', title: 'Approve a workspace folder', body: 'Only folders you approve can be scanned or changed.', to: '/projects', cta: 'Open My Projects' },
              { n: '2', title: 'Register a project', body: 'RepoPilot detects languages, frameworks, tests and missing setup.', to: '/projects', cta: 'Register a project' },
              { n: '3', title: 'Generate, scan, commit, publish', body: 'Preview every generated file, pass the security gate, then push to GitHub.', to: '/projects', cta: 'Choose a project' },
              { n: '4', title: 'Connect GitHub', body: 'Sign in once to load pull requests and publish from the workspace.', to: '/settings', cta: 'Open GitHub settings' },
            ].map((step) => (
              <div key={step.n} className="card p-4">
                <div className="mb-2 flex h-8 w-8 items-center justify-center rounded-lg bg-brand-600 text-sm font-bold text-white">{step.n}</div>
                <h3 className="text-sm font-semibold text-slate-900 dark:text-white">{step.title}</h3>
                <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">{step.body}</p>
                <Link to={step.to} className="mt-3 inline-flex items-center gap-1 text-sm font-semibold text-brand-600 hover:text-brand-500 dark:text-brand-300">
                  {step.cta} <ArrowRight className="h-4 w-4" />
                </Link>
              </div>
            ))}
          </div>
        </div>
      ) : (
        <div className="space-y-6">
          <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-3 xl:grid-cols-6">
            <StatCard label="Total projects" value={data.total_projects} icon={<FolderGit2 className="h-[18px] w-[18px]" />} tone="brand" to="/projects" />
            <StatCard label="Connected repos" value={data.connected_repositories} hint="Published to GitHub" icon={<CheckCircle2 className="h-[18px] w-[18px]" />} tone="emerald" />
            <StatCard label="Needs attention" value={data.projects_requiring_attention} hint="Missing setup or security issues" icon={<HeartPulse className="h-[18px] w-[18px]" />} tone={data.projects_requiring_attention ? 'amber' : 'slate'} to="/health" />
            <StatCard label="Security warnings" value={securityTotal} hint={`${data.security_warnings.critical} critical · ${data.security_warnings.high} high`} icon={<ShieldAlert className="h-[18px] w-[18px]" />} tone={securityTotal ? 'rose' : 'slate'} to="/security" />
            <StatCard label="Average readiness" value={data.average_readiness === null ? '—' : `${data.average_readiness}%`} hint={`${data.projects_scanned} project(s) security-scanned`} icon={<Sparkles className="h-[18px] w-[18px]" />} tone="brand" to="/health" />
            <StatCard label="Open tasks" value={data.open_tasks} hint={`${data.team_members} roster members`} icon={<ListChecks className="h-[18px] w-[18px]" />} tone={data.open_tasks ? 'amber' : 'slate'} to="/tasks" />
          </div>

          <div className="grid gap-6 lg:grid-cols-5">
            <section className="card p-5 lg:col-span-3">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Projects requiring attention</h2>
                {data.attention_projects.length > 0 && (
                  <Link to="/health" className="text-xs font-semibold text-brand-600 hover:text-brand-500 dark:text-brand-300">
                    View all
                  </Link>
                )}
              </div>
              {data.attention_projects.length === 0 ? (
                <div className="flex items-center gap-2 rounded-xl bg-emerald-50 px-4 py-3 text-sm text-emerald-800 dark:bg-emerald-500/10 dark:text-emerald-200">
                  <ShieldCheck className="h-4 w-4" /> Every project looks healthy. Keep it up.
                </div>
              ) : (
                <ul className="divide-y divide-slate-100 dark:divide-slate-800">
                  {data.attention_projects.map((project) => (
                    <li key={project.project_id} className="py-3 first:pt-0 last:pb-0">
                      <div className="flex items-center gap-3">
                        <ScoreRing score={project.readiness_score} size={42} stroke={5} />
                        <div className="min-w-0 flex-1">
                          <Link to={`/projects/${project.project_id}`} className="block truncate text-sm font-semibold text-slate-900 hover:text-brand-600 dark:text-white dark:hover:text-brand-300">
                            {project.name}
                          </Link>
                          <ul className="mt-0.5 space-y-0.5">
                            {project.reasons.map((reason) => (
                              <li key={reason} className="truncate text-xs text-slate-500 dark:text-slate-400">
                                {reason}
                              </li>
                            ))}
                          </ul>
                        </div>
                        <Link to={`/projects/${project.project_id}`} className="btn-secondary shrink-0 !px-2.5 !py-1.5 text-xs">
                          Open
                        </Link>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="card p-5 lg:col-span-2">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Quick actions</h2>
              </div>
              <div className="space-y-2">
                <Link to="/projects" className="flex items-center gap-3 rounded-xl border border-slate-200 px-3 py-2.5 text-sm font-medium text-slate-700 transition hover:border-brand-300 hover:bg-brand-50/50 dark:border-slate-800 dark:text-slate-200 dark:hover:border-brand-500/40 dark:hover:bg-brand-500/10">
                  <FolderGit2 className="h-4 w-4 text-brand-500" /> Register a project
                </Link>
                <Link to="/security" className="flex items-center gap-3 rounded-xl border border-slate-200 px-3 py-2.5 text-sm font-medium text-slate-700 transition hover:border-brand-300 hover:bg-brand-50/50 dark:border-slate-800 dark:text-slate-200 dark:hover:border-brand-500/40 dark:hover:bg-brand-500/10">
                  <ShieldCheck className="h-4 w-4 text-brand-500" /> Run a security scan
                </Link>
                <Link to="/health" className="flex items-center gap-3 rounded-xl border border-slate-200 px-3 py-2.5 text-sm font-medium text-slate-700 transition hover:border-brand-300 hover:bg-brand-50/50 dark:border-slate-800 dark:text-slate-200 dark:hover:border-brand-500/40 dark:hover:bg-brand-500/10">
                  <HeartPulse className="h-4 w-4 text-brand-500" /> Review project health
                </Link>
                <Link to="/tasks" className="flex items-center gap-3 rounded-xl border border-slate-200 px-3 py-2.5 text-sm font-medium text-slate-700 transition hover:border-brand-300 hover:bg-brand-50/50 dark:border-slate-800 dark:text-slate-200 dark:hover:border-brand-500/40 dark:hover:bg-brand-500/10">
                  <ListChecks className="h-4 w-4 text-brand-500" /> Plan team work
                </Link>
                <Link to="/reports" className="flex items-center gap-3 rounded-xl border border-slate-200 px-3 py-2.5 text-sm font-medium text-slate-700 transition hover:border-brand-300 hover:bg-brand-50/50 dark:border-slate-800 dark:text-slate-200 dark:hover:border-brand-500/40 dark:hover:bg-brand-500/10">
                  <FileBarChart className="h-4 w-4 text-brand-500" /> View reports
                </Link>
              </div>
            </section>
          </div>

          <section className="card p-5">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
                <Activity className="h-4 w-4 text-slate-400" /> Recent operations
              </h2>
              <Link to="/activity" className="text-xs font-semibold text-brand-600 hover:text-brand-500 dark:text-brand-300">
                Full activity log
              </Link>
            </div>
            {data.recent_operations.length === 0 ? (
              <p className="text-sm text-slate-500 dark:text-slate-400">No operations recorded yet.</p>
            ) : (
              <ul className="divide-y divide-slate-100 dark:divide-slate-800">
                {data.recent_operations.map((entry) => (
                  <li key={entry.id} className="flex flex-col gap-1 py-2.5 sm:flex-row sm:items-center sm:gap-3">
                    <div className="flex min-w-0 flex-1 items-center gap-2.5">
                      <GitCommitHorizontal className="h-4 w-4 shrink-0 text-slate-400" />
                      <span className="min-w-0 flex-1 truncate text-sm text-slate-700 dark:text-slate-200">{entry.summary}</span>
                    </div>
                    <div className="flex items-center gap-2 pl-6 sm:pl-0">
                      <span className="text-[11px] uppercase tracking-wide text-slate-400">{ACTION_LABELS[entry.action] ?? entry.action}</span>
                      <StatusBadge status={entry.status} />
                      <span className="whitespace-nowrap text-xs text-slate-400">{formatDateTime(entry.timestamp)}</span>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
