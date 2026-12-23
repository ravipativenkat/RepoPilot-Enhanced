import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { FolderGit2, ShieldAlert, ShieldCheck } from 'lucide-react';
import { api, errorMessage } from '../lib/api';
import type { ProjectDetail, ProjectSummary } from '../lib/types';
import { EmptyState, ErrorBanner, LoadingBlock, PageHeader, SecurityStatusBadge } from '../components/ui';
import SecurityPanel from '../components/SecurityPanel';

export default function SecurityCenter() {
  const [projects, setProjects] = useState<ProjectDetail[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);

  const load = useCallback(async () => {
    try {
      const list = await api.get<{ projects: ProjectSummary[] } | ProjectSummary[]>('/projects');
      const summaries = Array.isArray(list) ? list : list.projects;
      const details = await Promise.all(summaries.map((p) => api.get<ProjectDetail>(`/projects/${p.id}`)));
      setProjects(details);
      setError(null);
      setSelectedId((current) => {
        if (current !== null && details.some((d) => d.id === current)) return current;
        const risky = details.find((d) => d.security.findings_count > 0 || d.security.status === 'not_scanned');
        return (risky ?? details[0])?.id ?? null;
      });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const refreshAll = useCallback(() => {
    setRefreshKey((k) => k + 1);
  }, []);

  const selected = projects.find((p) => p.id === selectedId) ?? null;

  return (
    <div>
      <PageHeader
        title="Security Center"
        subtitle="Scan every project for exposed secrets and sensitive files. Commits and pushes are blocked while findings are open unless you bypass with an audited reason."
      />

      <ErrorBanner message={error} onDismiss={() => setError(null)} />

      {loading ? (
        <LoadingBlock label="Loading security status…" />
      ) : projects.length === 0 ? (
        <EmptyState icon={<ShieldCheck className="h-5 w-5" />} title="No projects to scan yet">
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Add a workspace folder and register a project first, then come back to run a secret scan.
          </p>
          <Link to="/projects" className="btn-primary mt-3">Go to My Projects</Link>
        </EmptyState>
      ) : (
        <div className="grid gap-5 lg:grid-cols-[280px_1fr]">
          <aside className="space-y-2">
            {projects.map((p) => {
              const active = p.id === selectedId;
              return (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => setSelectedId(p.id)}
                  className={`w-full rounded-xl border p-3 text-left transition ${
                    active
                      ? 'border-brand-500 bg-brand-50/60 dark:border-brand-400 dark:bg-brand-500/10'
                      : 'border-slate-200 bg-white hover:border-slate-300 dark:border-slate-800 dark:bg-slate-900/60 dark:hover:border-slate-700'
                  }`}
                >
                  <p className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
                    <FolderGit2 className="h-4 w-4 shrink-0 text-brand-500" />
                    <span className="truncate">{p.name}</span>
                  </p>
                  <div className="mt-2 flex flex-wrap items-center gap-1.5">
                    <SecurityStatusBadge status={p.security.status} />
                    {p.security.findings_count > 0 && (
                      <span className="chip bg-rose-100 text-rose-700 dark:bg-rose-500/15 dark:text-rose-300">
                        <ShieldAlert className="mr-1 h-3 w-3" /> {p.security.findings_count}
                      </span>
                    )}
                  </div>
                </button>
              );
            })}
          </aside>

          <div className="min-w-0">
            {selected && (
              <>
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-lg font-semibold text-slate-900 dark:text-white">{selected.name}</h2>
                  <Link to={`/projects/${selected.id}?tab=security`} className="btn-ghost text-xs">
                    Open project
                  </Link>
                </div>
                <SecurityPanel projectId={selected.id} refreshKey={refreshKey} onChanged={refreshAll} />
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
