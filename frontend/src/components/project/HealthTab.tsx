import { useState } from 'react';
import { Check, Circle, RefreshCw, Sparkles, X } from 'lucide-react';
import { api, errorMessage } from '../../lib/api';
import type { CompletenessItem, ProjectDetail } from '../../lib/types';
import { ErrorBanner, ScoreRing, Spinner, useToast } from '../ui';

type PlanKind = 'gitignore' | 'readme' | 'contributing' | 'license' | 'env_example' | 'bundle';

const GROUPS: { key: 'required' | 'recommended' | 'optional' | 'not_applicable'; title: string; hint: string }[] = [
  { key: 'required', title: 'Required', hint: 'Core files every healthy repository should have.' },
  { key: 'recommended', title: 'Recommended', hint: 'Strongly suggested for collaboration and safety.' },
  { key: 'optional', title: 'Optional', hint: 'Nice to have — small score impact.' },
  { key: 'not_applicable', title: 'Not applicable', hint: 'Not relevant to the detected stack.' },
];

export default function HealthTab({
  project,
  refreshKey,
  onReload,
  openPlan,
  onInitGit,
}: {
  project: ProjectDetail;
  refreshKey: number;
  onReload: () => Promise<void>;
  openPlan: (kind: PlanKind, options?: Record<string, unknown>) => Promise<void>;
  onInitGit: () => Promise<void>;
}) {
  const toast = useToast();
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const completeness = project.completeness;

  async function recalculate() {
    setBusy('recalc');
    setError(null);
    try {
      await api.get(`/projects/${project.id}/completeness`);
      toast('success', 'Project health recalculated.');
      await onReload();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  async function fix(item: CompletenessItem) {
    if (!item.auto_fix) return;
    setBusy(item.id);
    setError(null);
    try {
      if (item.auto_fix === 'git_init') {
        await onInitGit();
      } else if (item.auto_fix.startsWith('plan:')) {
        await openPlan(item.auto_fix.slice(5) as PlanKind);
      }
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  const counts = completeness.counts;

  return (
    <div className="space-y-5" key={refreshKey}>
      <ErrorBanner message={error} onDismiss={() => setError(null)} />

      <section className="card p-4">
        <div className="flex flex-wrap items-center gap-5">
          <ScoreRing score={completeness.score} showGrade size={104} />
          <div className="min-w-[200px] flex-1">
            <h3 className="flex items-center gap-2 text-base font-semibold text-slate-900 dark:text-white">
              Repository readiness
              {completeness.grade && <span className="chip bg-brand-50 text-brand-700 dark:bg-brand-500/15 dark:text-brand-200">Grade {completeness.grade}</span>}
            </h3>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
              {completeness.earned} of {completeness.possible} points earned across {counts.applicable ?? 0} applicable checks.
            </p>
            <div className="mt-2 flex flex-wrap gap-1.5">
              <span className="chip bg-emerald-100 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300">{counts.present ?? 0} present</span>
              {(counts.missing_required ?? 0) > 0 && <span className="chip bg-rose-100 text-rose-700 dark:bg-rose-500/15 dark:text-rose-300">{counts.missing_required} required missing</span>}
              {(counts.missing_recommended ?? 0) > 0 && <span className="chip bg-amber-100 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300">{counts.missing_recommended} recommended missing</span>}
              {(counts.missing_optional ?? 0) > 0 && <span className="chip bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300">{counts.missing_optional} optional missing</span>}
            </div>
          </div>
          <button className="btn-secondary" onClick={recalculate} disabled={busy !== null}>
            {busy === 'recalc' ? <Spinner /> : <RefreshCw className="h-4 w-4" />} Recalculate
          </button>
        </div>
      </section>

      {GROUPS.map((group) => {
        const items = completeness.items.filter((i) => i.category === group.key);
        if (items.length === 0) return null;
        const present = items.filter((i) => i.present).length;
        return (
          <section key={group.key} className="card p-4">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h3 className="text-base font-semibold text-slate-900 dark:text-white">
                {group.title} <span className="ml-1 text-sm font-normal text-slate-500">{present}/{items.length}</span>
              </h3>
              <p className="text-xs text-slate-500 dark:text-slate-400">{group.hint}</p>
            </div>
            <ul className="mt-3 divide-y divide-slate-100 dark:divide-slate-800">
              {items.map((item) => (
                <li key={item.id} className="flex flex-wrap items-start gap-3 py-2.5">
                  <span
                    className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full ${
                      item.present
                        ? 'bg-emerald-100 text-emerald-600 dark:bg-emerald-500/15 dark:text-emerald-400'
                        : group.key === 'required'
                          ? 'bg-rose-100 text-rose-600 dark:bg-rose-500/15 dark:text-rose-300'
                          : 'bg-slate-100 text-slate-400 dark:bg-slate-800'
                    }`}
                  >
                    {item.present ? <Check className="h-3 w-3" /> : group.key === 'required' ? <X className="h-3 w-3" /> : <Circle className="h-2.5 w-2.5" />}
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-medium text-slate-900 dark:text-white">
                      {item.title}
                      <span className="ml-2 text-xs font-normal text-slate-500">+{item.weight} pt{item.weight === 1 ? '' : 's'}</span>
                    </p>
                    <p className="text-xs text-slate-500 dark:text-slate-400">{item.why}</p>
                    {!item.present && item.detail && <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-300">{item.detail}</p>}
                  </div>
                  {!item.present && item.auto_fix && group.key !== 'not_applicable' && (
                    <button className="btn-secondary text-xs" onClick={() => fix(item)} disabled={busy !== null}>
                      {busy === item.id ? <Spinner className="h-3.5 w-3.5" /> : <Sparkles className="h-3.5 w-3.5" />}
                      {item.auto_fix === 'git_init' ? 'Initialize Git' : 'Preview & fix'}
                    </button>
                  )}
                </li>
              ))}
            </ul>
          </section>
        );
      })}
    </div>
  );
}
