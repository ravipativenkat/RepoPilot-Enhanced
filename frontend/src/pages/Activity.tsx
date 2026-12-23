import { useCallback, useEffect, useState } from 'react';
import { ChevronDown, ChevronRight, RefreshCw } from 'lucide-react';
import { api, errorMessage } from '../lib/api';
import { ACTION_LABELS, formatDateTime } from '../lib/format';
import type { AuditEntry, ProjectSummary } from '../lib/types';
import { EmptyState, ErrorBanner, LoadingBlock, PageHeader, StatusBadge } from '../components/ui';

const PAGE_SIZE = 25;

export default function ActivityPage() {
  const [entries, setEntries] = useState<AuditEntry[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState('');
  const [projectId, setProjectId] = useState('');
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [expanded, setExpanded] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({ page: String(page), page_size: String(PAGE_SIZE) });
      if (status) params.set('status', status);
      if (projectId) params.set('project_id', projectId);
      const data = await api.get<{ entries: AuditEntry[]; total: number }>(`/activity?${params.toString()}`);
      setEntries(data.entries);
      setTotal(data.total);
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [page, status, projectId]);

  useEffect(() => {
    api.get<{ projects: ProjectSummary[] }>('/projects').then((data) => setProjects(data.projects)).catch(() => {});
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div>
      <PageHeader
        title="Activity Log"
        subtitle="Every action RepoPilot takes is recorded here. Sensitive values are always redacted."
        actions={
          <button className="btn-secondary" onClick={load}>
            <RefreshCw className="h-4 w-4" /> Refresh
          </button>
        }
      />
      <ErrorBanner message={error} />

      <div className="mb-4 flex flex-wrap gap-3">
        <div>
          <label className="label" htmlFor="filter-status">Status</label>
          <select id="filter-status" className="field !w-auto" value={status} onChange={(e) => { setPage(1); setStatus(e.target.value); }}>
            <option value="">All statuses</option>
            <option value="success">Success</option>
            <option value="blocked">Blocked</option>
            <option value="failed">Failed</option>
          </select>
        </div>
        <div>
          <label className="label" htmlFor="filter-project">Project</label>
          <select id="filter-project" className="field !w-auto" value={projectId} onChange={(e) => { setPage(1); setProjectId(e.target.value); }}>
            <option value="">All projects</option>
            {projects.map((project) => (
              <option key={project.id} value={project.id}>{project.name}</option>
            ))}
          </select>
        </div>
      </div>

      {loading ? (
        <LoadingBlock label="Loading activity…" />
      ) : entries.length === 0 ? (
        <EmptyState icon={<RefreshCw className="h-6 w-6" />} title="No activity yet">
          Actions like registering a project, applying files, committing or scanning appear here.
        </EmptyState>
      ) : (
        <div className="card overflow-hidden">
          <ul className="divide-y divide-slate-100 dark:divide-slate-800">
            {entries.map((entry) => (
              <li key={entry.id}>
                <button
                  className="flex w-full items-start gap-3 px-4 py-3 text-left transition hover:bg-slate-50 dark:hover:bg-slate-800/50"
                  onClick={() => setExpanded(expanded === entry.id ? null : entry.id)}
                  aria-expanded={expanded === entry.id}
                >
                  {expanded === entry.id ? <ChevronDown className="mt-0.5 h-4 w-4 shrink-0 text-slate-400" /> : <ChevronRight className="mt-0.5 h-4 w-4 shrink-0 text-slate-400" />}
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="chip bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300">{ACTION_LABELS[entry.action] ?? entry.action}</span>
                      <StatusBadge status={entry.status} />
                      <span className="text-xs text-slate-400">{formatDateTime(entry.timestamp)}</span>
                    </div>
                    <p className="mt-1 break-words text-sm text-slate-700 dark:text-slate-200">{entry.summary}</p>
                    {entry.error && <p className="mt-1 break-words text-xs text-rose-600 dark:text-rose-300">{entry.error}</p>}
                  </div>
                </button>
                {expanded === entry.id && (
                  <div className="border-t border-slate-100 bg-slate-50 px-4 py-3 dark:border-slate-800 dark:bg-slate-950/50">
                    <div className="mono overflow-x-auto whitespace-pre-wrap break-all text-xs text-slate-600 dark:text-slate-300">
                      {JSON.stringify(entry.details, null, 2)}
                    </div>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}

      {total > PAGE_SIZE && (
        <div className="mt-4 flex items-center justify-between text-sm">
          <span className="text-slate-500 dark:text-slate-400">
            Page {page} of {pages} · {total} entries
          </span>
          <div className="flex gap-2">
            <button className="btn-secondary" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Previous</button>
            <button className="btn-secondary" disabled={page >= pages} onClick={() => setPage((p) => p + 1)}>Next</button>
          </div>
        </div>
      )}
    </div>
  );
}
