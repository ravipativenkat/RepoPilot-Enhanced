import { useCallback, useEffect, useState } from 'react';
import { Activity, BarChart3, Download, FileJson2, FileSpreadsheet, Printer, Save, ShieldCheck, Trash2 } from 'lucide-react';
import { api, errorMessage } from '../lib/api';
import { formatDateTime } from '../lib/format';
import type { ProjectSummary } from '../lib/types';
import { Chip, EmptyState, ErrorBanner, LoadingBlock, PageHeader } from '../components/ui';

type Report = {
  generated_at: string;
  period_days: number;
  summary: { projects: number; average_readiness: number | null; connected_repositories: number; open_tasks: number; activity_events: number; security_findings: number };
  security_by_severity: Record<string, number>;
  tasks_by_status: Record<string, number>;
  projects: { project_id: number; project: string; path: string; readiness: number | null; github_repository: string | null; security_status: string; security_findings: number; open_tasks: number; last_scanned_at: string | null }[];
  recent_activity: { timestamp: string; project_id: number | null; action: string; status: string; summary: string }[];
};
type Snapshot = { id: number; name: string; project_id: number | null; period_days: number; created_at: string; report: Report };

function download(filename: string, content: string, type: string) {
  const blob = new Blob([content], { type });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url; link.download = filename; link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function csvCell(value: unknown) {
  const text = value === null || value === undefined ? '' : String(value);
  return `"${text.replace(/"/g, '""')}"`;
}

export default function ReportsPage() {
  const [report, setReport] = useState<Report | null>(null);
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [days, setDays] = useState(30);
  const [projectId, setProjectId] = useState<number | ''>('');
  const [snapshots, setSnapshots] = useState<Snapshot[]>([]);
  const [snapshotName, setSnapshotName] = useState('');
  const [saving, setSaving] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const query = new URLSearchParams({ days: String(days) });
      if (projectId) query.set('project_id', String(projectId));
      const [data, projectData, snapshotData] = await Promise.all([
        api.get<Report>(`/reports?${query.toString()}`),
        api.get<{ projects: ProjectSummary[] }>('/projects'),
        api.get<{ snapshots: Snapshot[] }>('/reports/snapshots'),
      ]);
      setReport(data); setProjects(projectData.projects); setSnapshots(snapshotData.snapshots); setError(null);
    } catch (err) { setError(errorMessage(err)); }
    finally { setLoading(false); }
  }, [days, projectId]);

  useEffect(() => { refresh(); }, [refresh]);

  if (loading && !report) return <LoadingBlock label="Building reports…" />;

  function exportJson() {
    if (!report) return;
    download(`repopilot-report-${new Date().toISOString().slice(0, 10)}.json`, JSON.stringify(report, null, 2), 'application/json');
  }

  function exportCsv() {
    if (!report) return;
    const headers = ['Project', 'Path', 'Readiness', 'GitHub repository', 'Security status', 'Security findings', 'Open tasks', 'Last scanned'];
    const rows = report.projects.map((item) => [item.project, item.path, item.readiness, item.github_repository, item.security_status, item.security_findings, item.open_tasks, item.last_scanned_at]);
    const csv = [headers, ...rows].map((row) => row.map(csvCell).join(',')).join('\r\n');
    download(`repopilot-report-${new Date().toISOString().slice(0, 10)}.csv`, csv, 'text/csv;charset=utf-8');
  }

  async function saveSnapshot() {
    if (!report) return;
    const name = snapshotName.trim() || `Report · ${new Date().toLocaleDateString()}`;
    setSaving(true);
    try {
      await api.post('/reports/snapshots', { name, project_id: projectId || null, period_days: days, report });
      setSnapshotName('');
      await refresh();
    } catch (err) { setError(errorMessage(err)); }
    finally { setSaving(false); }
  }

  async function deleteSnapshot(snapshot: Snapshot) {
    if (!window.confirm(`Delete saved snapshot “${snapshot.name}”?`)) return;
    try {
      await api.del(`/reports/snapshots/${snapshot.id}`);
      setSnapshots((items) => items.filter((item) => item.id !== snapshot.id));
    } catch (err) { setError(errorMessage(err)); }
  }

  if (!report) return <ErrorBanner message={error ?? 'Report data is unavailable.'} />;
  const maxTaskCount = Math.max(1, ...Object.values(report.tasks_by_status));
  const maxFindingCount = Math.max(1, ...Object.values(report.security_by_severity));
  const taskLabels: Record<string, string> = { backlog: 'Backlog', todo: 'To do', in_progress: 'In progress', review: 'Review', done: 'Done' };
  const severityColors: Record<string, string> = { critical: 'bg-rose-500', high: 'bg-orange-500', medium: 'bg-amber-500', low: 'bg-sky-500' };

  return (
    <div className="space-y-6">
      <PageHeader title="Reports & exports" subtitle="A clear snapshot of readiness, GitHub connections, security findings, task flow and recent operations." actions={<><button className="btn-secondary" onClick={exportCsv}><FileSpreadsheet className="h-4 w-4" /> Export CSV</button><button className="btn-secondary" onClick={exportJson}><FileJson2 className="h-4 w-4" /> Export JSON</button><button className="btn-primary" onClick={() => window.print()}><Printer className="h-4 w-4" /> Print / PDF</button></>} />
      <ErrorBanner message={error} />
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
        <div><label className="label" htmlFor="report-period">Reporting period</label><select id="report-period" className="field min-w-44" value={days} onChange={(event) => setDays(Number(event.target.value))}><option value={7}>Last 7 days</option><option value={30}>Last 30 days</option><option value={90}>Last 90 days</option><option value={365}>Last 12 months</option></select></div>
        <div><label className="label" htmlFor="report-project">Project</label><select id="report-project" className="field min-w-56" value={projectId} onChange={(event) => setProjectId(event.target.value ? Number(event.target.value) : '')}><option value="">All projects</option>{projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}</select></div>
        <p className="pb-2 text-xs text-slate-500 dark:text-slate-400">Generated {formatDateTime(report.generated_at)}</p>
      </div>

      <section className="card flex flex-col gap-3 p-4 sm:flex-row sm:items-end sm:justify-between">
        <div className="min-w-0 flex-1"><label className="label" htmlFor="snapshot-name">Save this report snapshot</label><input id="snapshot-name" className="field" maxLength={160} value={snapshotName} onChange={(event) => setSnapshotName(event.target.value)} placeholder={`Report · ${new Date().toLocaleDateString()}`} /></div>
        <button className="btn-secondary shrink-0" onClick={saveSnapshot} disabled={saving}>{saving ? 'Saving…' : <><Save className="h-4 w-4" /> Save snapshot</>}</button>
        <p className="text-xs text-slate-500 dark:text-slate-400 sm:max-w-xs">Snapshots keep the current report data so you can compare or export it later.</p>
      </section>

      <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        <Metric label="Projects" value={report.summary.projects} icon={<BarChart3 className="h-4 w-4" />} />
        <Metric label="Average readiness" value={report.summary.average_readiness === null ? '—' : `${report.summary.average_readiness}%`} icon={<Activity className="h-4 w-4" />} />
        <Metric label="Connected GitHub repos" value={report.summary.connected_repositories} icon={<FileJson2 className="h-4 w-4" />} />
        <Metric label="Open tasks" value={report.summary.open_tasks} icon={<FileSpreadsheet className="h-4 w-4" />} />
        <Metric label="Security findings" value={report.summary.security_findings} icon={<ShieldCheck className="h-4 w-4" />} danger={report.summary.security_findings > 0} />
      </section>

      <div className="grid gap-5 xl:grid-cols-2">
        <section className="card p-5">
          <div className="mb-4"><h2 className="section-title">Task flow</h2><p className="section-copy">Current work items by Kanban status.</p></div>
          <div className="space-y-3">{Object.entries(report.tasks_by_status).map(([status, count]) => <div key={status} className="grid grid-cols-[92px_1fr_32px] items-center gap-3 text-xs"><span className="text-slate-600 dark:text-slate-300">{taskLabels[status] ?? status}</span><div className="h-2.5 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800"><div className="h-full rounded-full bg-brand-500 transition-all" style={{ width: `${count ? Math.max(5, count / maxTaskCount * 100) : 0}%` }} /></div><span className="text-right font-semibold text-slate-800 dark:text-slate-100">{count}</span></div>)}</div>
        </section>
        <section className="card p-5">
          <div className="mb-4"><h2 className="section-title">Security findings</h2><p className="section-copy">Findings from completed scans in the selected period.</p></div>
          <div className="space-y-3">{Object.entries(report.security_by_severity).map(([severity, count]) => <div key={severity} className="grid grid-cols-[92px_1fr_32px] items-center gap-3 text-xs"><span className="capitalize text-slate-600 dark:text-slate-300">{severity}</span><div className="h-2.5 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800"><div className={`h-full rounded-full ${severityColors[severity] ?? 'bg-slate-400'}`} style={{ width: `${count ? Math.max(5, count / maxFindingCount * 100) : 0}%` }} /></div><span className="text-right font-semibold text-slate-800 dark:text-slate-100">{count}</span></div>)}</div>
        </section>
      </div>

      <section className="card overflow-hidden">
        <div className="border-b border-slate-200 px-5 py-4 dark:border-slate-800"><h2 className="section-title">Repository health</h2><p className="section-copy">Project-level snapshot with links back to the work that needs attention.</p></div>
        {report.projects.length === 0 ? <div className="p-5"><EmptyState icon={<BarChart3 className="h-6 w-6" />} title="No project data for this report"><p>Register a workspace project to start building reports.</p></EmptyState></div> : <div className="overflow-x-auto"><table className="w-full min-w-[760px] text-left text-sm"><thead className="bg-slate-50 text-[11px] uppercase tracking-wide text-slate-500 dark:bg-slate-950/60 dark:text-slate-400"><tr><th className="px-5 py-3 font-semibold">Project</th><th className="px-4 py-3 font-semibold">Readiness</th><th className="px-4 py-3 font-semibold">Security</th><th className="px-4 py-3 font-semibold">Open tasks</th><th className="px-5 py-3 font-semibold">Last scan</th></tr></thead><tbody className="divide-y divide-slate-100 dark:divide-slate-800">{report.projects.map((project) => <tr key={project.project_id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40"><td className="px-5 py-3"><div className="font-semibold text-slate-900 dark:text-white">{project.project}</div><div className="mono mt-0.5 max-w-sm truncate text-[11px] text-slate-400">{project.github_repository ?? project.path}</div></td><td className="px-4 py-3"><Chip tone={project.readiness !== null && project.readiness >= 80 ? 'emerald' : 'amber'}>{project.readiness === null ? 'Not scanned' : `${project.readiness}%`}</Chip></td><td className="px-4 py-3"><span className="capitalize text-slate-600 dark:text-slate-300">{project.security_status.replace(/_/g, ' ')}</span>{project.security_findings > 0 && <span className="ml-2 text-xs font-semibold text-rose-600 dark:text-rose-300">{project.security_findings} findings</span>}</td><td className="px-4 py-3 text-slate-700 dark:text-slate-200">{project.open_tasks}</td><td className="px-5 py-3 text-xs text-slate-500 dark:text-slate-400">{formatDateTime(project.last_scanned_at)}</td></tr>)}</tbody></table></div>}
      </section>

      <section className="card p-5">
        <div className="mb-3 flex items-center justify-between"><div><h2 className="section-title">Recent operations</h2><p className="section-copy">Audited activity over the selected period, up to 30 most recent events.</p></div><Chip>{report.summary.activity_events} events</Chip></div>
        {report.recent_activity.length === 0 ? <p className="text-sm text-slate-500 dark:text-slate-400">No operations recorded during this period.</p> : <div className="divide-y divide-slate-100 dark:divide-slate-800">{report.recent_activity.map((item, index) => <div key={`${item.timestamp}-${index}`} className="flex flex-col gap-1 py-3 sm:flex-row sm:items-center"><span className="min-w-0 flex-1 text-sm text-slate-700 dark:text-slate-200">{item.summary}</span><div className="flex items-center gap-2 text-xs text-slate-400"><span className="capitalize">{item.status}</span><span>{formatDateTime(item.timestamp)}</span></div></div>)}</div>}
      </section>
      <section className="card p-5">
        <div className="mb-3 flex items-center justify-between gap-3"><div><h2 className="section-title">Saved snapshots</h2><p className="section-copy">Latest 50 saved report versions stored on this computer.</p></div><Chip>{snapshots.length} saved</Chip></div>
        {snapshots.length === 0 ? <p className="text-sm text-slate-500 dark:text-slate-400">No snapshots saved yet.</p> : <div className="divide-y divide-slate-100 dark:divide-slate-800">{snapshots.map((snapshot) => <article key={snapshot.id} className="flex flex-col gap-2 py-3 sm:flex-row sm:items-center"><div className="min-w-0 flex-1"><div className="truncate text-sm font-semibold text-slate-800 dark:text-slate-100">{snapshot.name}</div><div className="mt-1 text-xs text-slate-500 dark:text-slate-400">{snapshot.period_days} day period · {snapshot.report.summary.projects} projects · {formatDateTime(snapshot.created_at)}</div></div><div className="flex items-center gap-2"><button className="btn-secondary !px-2.5 !py-1.5 text-xs" onClick={() => download(`repopilot-snapshot-${snapshot.id}.json`, JSON.stringify(snapshot.report, null, 2), 'application/json')}><Download className="h-3.5 w-3.5" /> Export</button><button className="btn-ghost !p-2 text-rose-600 dark:text-rose-300" onClick={() => deleteSnapshot(snapshot)} aria-label={`Delete ${snapshot.name}`}><Trash2 className="h-4 w-4" /></button></div></article>)}</div>}
      </section>
      <div className="print-only text-xs text-slate-500">RepoPilot local report · {formatDateTime(report.generated_at)}</div>
    </div>
  );
}

function Metric({ label, value, icon, danger = false }: { label: string; value: string | number; icon: React.ReactNode; danger?: boolean }) {
  return <div className="card p-4"><div className="flex items-center justify-between"><span className="text-xs font-medium text-slate-500 dark:text-slate-400">{label}</span><span className={`flex h-8 w-8 items-center justify-center rounded-xl ${danger ? 'bg-rose-50 text-rose-600 dark:bg-rose-500/10 dark:text-rose-300' : 'bg-brand-50 text-brand-600 dark:bg-brand-500/10 dark:text-brand-300'}`}>{icon}</span></div><div className={`mt-2 text-2xl font-bold tracking-tight ${danger ? 'text-rose-600 dark:text-rose-300' : 'text-slate-900 dark:text-white'}`}>{value}</div></div>;
}
