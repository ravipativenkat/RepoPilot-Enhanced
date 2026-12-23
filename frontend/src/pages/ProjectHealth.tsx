import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, HeartPulse } from 'lucide-react';
import { api, errorMessage } from '../lib/api';
import type { ProjectDetail, ProjectSummary } from '../lib/types';
import { EmptyState, ErrorBanner, LoadingBlock, PageHeader, ScoreRing } from '../components/ui';

export default function ProjectHealth() {
  const [projects, setProjects] = useState<ProjectDetail[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const list = await api.get<{ projects: ProjectSummary[] } | ProjectSummary[]>('/projects');
      const summaries = Array.isArray(list) ? list : list.projects;
      const details = await Promise.all(summaries.map((p) => api.get<ProjectDetail>(`/projects/${p.id}`)));
      setProjects(details.sort((a, b) => (a.readiness_score ?? 0) - (b.readiness_score ?? 0)));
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

  return (
    <div>
      <PageHeader
        title="Project Health"
        subtitle="Repository readiness across every registered project — required, recommended and optional files scored from real detection results."
      />

      <ErrorBanner message={error} onDismiss={() => setError(null)} />

      {loading ? (
        <LoadingBlock label="Checking project health…" />
      ) : projects.length === 0 ? (
        <EmptyState icon={<HeartPulse className="h-5 w-5" />} title="No projects to check yet">
          <p className="text-sm text-slate-500 dark:text-slate-400">Register a project to see its readiness score and what is missing.</p>
          <Link to="/projects" className="btn-primary mt-3">Go to My Projects</Link>
        </EmptyState>
      ) : (
        <div className="grid gap-4 xl:grid-cols-2">
          {projects.map((p) => {
            const missingRequired = p.completeness.items.filter((i) => !i.present && i.category === 'required');
            const missingRecommended = p.completeness.items.filter((i) => !i.present && i.category === 'recommended');
            const missingOptional = p.completeness.items.filter((i) => !i.present && i.category === 'optional');
            return (
              <section key={p.id} className="card flex flex-col p-4">
                <div className="flex flex-wrap items-start gap-4">
                  <ScoreRing score={p.readiness_score} size={72} showGrade />
                  <div className="min-w-0 flex-1">
                    <h3 className="truncate text-base font-semibold text-slate-900 dark:text-white">{p.name}</h3>
                    <p className="mono truncate text-xs text-slate-500 dark:text-slate-400" title={p.path}>{p.path}</p>
                    <div className="mt-1.5 flex flex-wrap gap-1.5">
                      <span className="chip bg-brand-50 text-brand-700 dark:bg-brand-500/15 dark:text-brand-200">Grade {p.completeness.grade}</span>
                      <span className="chip bg-emerald-100 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300">
                        {p.completeness.counts.present ?? 0}/{p.completeness.counts.applicable ?? 0} present
                      </span>
                      {missingRequired.length > 0 && (
                        <span className="chip bg-rose-100 text-rose-700 dark:bg-rose-500/15 dark:text-rose-300">{missingRequired.length} required missing</span>
                      )}
                    </div>
                  </div>
                </div>

                <div className="mt-3 flex-1 space-y-2 text-sm">
                  {missingRequired.length === 0 && missingRecommended.length === 0 ? (
                    <p className="text-emerald-700 dark:text-emerald-400">All required and recommended checks are present.</p>
                  ) : (
                    <>
                      {missingRequired.length > 0 && (
                        <Missing title="Required" tone="rose" items={missingRequired.map((i) => i.title)} />
                      )}
                      {missingRecommended.length > 0 && (
                        <Missing title="Recommended" tone="amber" items={missingRecommended.map((i) => i.title)} />
                      )}
                      {missingOptional.length > 0 && (
                        <Missing title="Optional" tone="slate" items={missingOptional.map((i) => i.title)} />
                      )}
                    </>
                  )}
                </div>

                <div className="mt-4 flex justify-end">
                  <Link to={`/projects/${p.id}?tab=health`} className="btn-secondary text-sm">
                    Open health details <ArrowRight className="h-4 w-4" />
                  </Link>
                </div>
              </section>
            );
          })}
        </div>
      )}
    </div>
  );
}

function Missing({ title, tone, items }: { title: string; tone: 'rose' | 'amber' | 'slate'; items: string[] }) {
  const tones: Record<string, string> = {
    rose: 'text-rose-600 dark:text-rose-400',
    amber: 'text-amber-700 dark:text-amber-400',
    slate: 'text-slate-500 dark:text-slate-400',
  };
  return (
    <div>
      <p className={`text-xs font-semibold uppercase tracking-wide ${tones[tone]}`}>{title} missing</p>
      <div className="mt-1 flex flex-wrap gap-1.5">
        {items.slice(0, 8).map((t) => (
          <span key={t} className="chip bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300">{t}</span>
        ))}
        {items.length > 8 && <span className="text-xs text-slate-500">+{items.length - 8} more</span>}
      </div>
    </div>
  );
}
