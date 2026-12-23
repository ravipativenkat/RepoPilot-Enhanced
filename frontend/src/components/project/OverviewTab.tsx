import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from 'react';
import {
  AlertTriangle,
  BookOpen,
  Check,
  Code2,
  FileText,
  FolderTree,
  GitBranch,
  Info,
  Layers,
  Package,
  Pencil,
  RefreshCw,
  Sparkles,
  Variable,
  X,
} from 'lucide-react';
import { api, errorMessage } from '../../lib/api';
import { scoreStroke } from '../../lib/format';
import type { Completeness, ProjectDetail } from '../../lib/types';
import { ScoreRing, Spinner, useToast } from '../ui';

interface Recommendation {
  id: string;
  priority: 'high' | 'medium' | 'low';
  title: string;
  detail: string;
  auto: string | null;
}

const pct = (confidence: number) => Math.round(confidence <= 1 ? confidence * 100 : confidence);

const PRIORITY_STYLES: Record<string, string> = {
  high: 'bg-rose-100 text-rose-700 dark:bg-rose-500/15 dark:text-rose-300',
  medium: 'bg-amber-100 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300',
  low: 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300',
};

export default function OverviewTab({
  project,
  refreshKey,
  onReload,
  openPlan,
  onInitGit,
  onOpenHealth,
}: {
  project: ProjectDetail;
  refreshKey: number;
  onReload: () => Promise<void>;
  openPlan: (kind: 'gitignore' | 'readme' | 'contributing' | 'license' | 'env_example' | 'bundle', options?: Record<string, unknown>) => Promise<void>;
  onInitGit: () => Promise<void>;
  onOpenHealth: () => void;
}) {
  const toast = useToast();
  const d = project.detection;
  const [recs, setRecs] = useState<Recommendation[]>([]);
  const [completeness, setCompleteness] = useState<Completeness>(project.completeness);
  const [recsLoading, setRecsLoading] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);

  const [editing, setEditing] = useState(false);
  const [language, setLanguage] = useState('');
  const [frameworks, setFrameworks] = useState('');
  const [managers, setManagers] = useState('');
  const [notes, setNotes] = useState('');

  const loadRecs = useCallback(async () => {
    try {
      const result = await api.get<{ recommendations: Recommendation[]; completeness: Completeness | null }>(
        `/projects/${project.id}/recommendations`,
      );
      setRecs(result.recommendations);
      if (result.completeness) setCompleteness(result.completeness);
    } catch {
      setRecs([]);
    } finally {
      setRecsLoading(false);
    }
  }, [project.id]);

  useEffect(() => {
    loadRecs();
  }, [loadRecs, refreshKey]);

  useEffect(() => {
    setCompleteness(project.completeness);
  }, [project.completeness]);

  function startEdit() {
    const o = project.overrides || {};
    setLanguage(o.primary_language ?? '');
    setFrameworks((o.frameworks ?? []).join(', '));
    setManagers((o.dependency_managers ?? []).join(', '));
    setNotes(o.notes ?? '');
    setEditing(true);
  }

  const splitList = (value: string) =>
    value
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);

  async function saveOverrides(event: FormEvent) {
    event.preventDefault();
    setBusy('overrides');
    try {
      await api.patch(`/projects/${project.id}`, {
        overrides: {
          primary_language: language.trim() || null,
          frameworks: splitList(frameworks),
          dependency_managers: splitList(managers),
          notes: notes.trim() || null,
        },
      });
      toast('success', 'Detection overrides saved.');
      setEditing(false);
      await onReload();
    } catch (err) {
      toast('error', errorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  async function clearOverrides() {
    setBusy('clear');
    try {
      await api.patch(`/projects/${project.id}`, { overrides: {} });
      toast('success', 'Overrides cleared. Detected values restored.');
      setEditing(false);
      await onReload();
    } catch (err) {
      toast('error', errorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  async function runRecommendation(rec: Recommendation) {
    if (!rec.auto) return;
    if (rec.auto === 'git_init') {
      setBusy(rec.id);
      try {
        await onInitGit();
      } finally {
        setBusy(null);
      }
      return;
    }
    if (rec.auto.startsWith('plan:')) {
      setBusy(rec.id);
      try {
        await openPlan(rec.auto.slice(5) as 'gitignore' | 'readme' | 'contributing' | 'license' | 'env_example' | 'bundle');
      } catch (err) {
        toast('error', errorMessage(err));
      } finally {
        setBusy(null);
      }
    }
  }

  const topLanguage = d.languages[0];
  const primaryConfidence =
    d.primary_language && topLanguage && topLanguage.name === d.primary_language ? pct(topLanguage.confidence) : null;
  const hasOverrides = Boolean(project.overrides && Object.keys(project.overrides).length > 0 && project.detection.has_overrides !== false);

  return (
    <div className="space-y-5">
      {hasOverrides && (
        <p className="flex items-center gap-2 rounded-xl bg-brand-50 px-3 py-2 text-sm text-brand-800 dark:bg-brand-500/10 dark:text-brand-200">
          <Info className="h-4 w-4" /> Detection values below include your manual overrides.
        </p>
      )}

      <section className="card p-4">
        <h3 className="flex items-center gap-2 text-base font-semibold text-slate-900 dark:text-white">
          <Layers className="h-4 w-4" /> Detected stack
        </h3>
        <dl className="mt-3 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <Fact icon={<Code2 className="h-3.5 w-3.5" />} label="Primary language" value={d.primary_language ?? 'Not detected'} hint={primaryConfidence !== null ? `${primaryConfidence}% confidence` : undefined} />
          <Fact icon={<Sparkles className="h-3.5 w-3.5" />} label="Project type" value={d.project_types.length > 0 ? d.project_types.join(', ') : 'Not detected'} />
          <Fact icon={<Package className="h-3.5 w-3.5" />} label="Dependency managers" value={d.dependency_managers.length > 0 ? d.dependency_managers.join(', ') : 'None detected'} />
          <Fact icon={<GitBranch className="h-3.5 w-3.5" />} label="Dependencies" value={d.dependencies_count ? `${d.dependencies_count} declared` : 'None found'} />
        </dl>

        <div className="mt-4 grid gap-4 lg:grid-cols-2">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">Languages</p>
            {d.languages.length === 0 ? (
              <p className="mt-1 text-sm text-slate-500">No recognised source files yet.</p>
            ) : (
              <ul className="mt-1.5 space-y-1.5">
                {d.languages.slice(0, 6).map((lang) => (
                  <li key={lang.name} className="text-sm">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium text-slate-800 dark:text-slate-100">{lang.name}</span>
                      <span className="text-xs text-slate-500">{pct(lang.confidence)}%</span>
                    </div>
                    <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
                      <div className={`h-full rounded-full ${scoreStroke(pct(lang.confidence))}`} style={{ width: `${Math.max(4, Math.min(100, pct(lang.confidence)))}%` }} />
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>
          <div className="space-y-3">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">Frameworks & tools</p>
              {d.frameworks.length === 0 ? (
                <p className="mt-1 text-sm text-slate-500">None detected.</p>
              ) : (
                <div className="mt-1.5 flex flex-wrap gap-1.5">
                  {d.frameworks.map((f) => (
                    <span key={f.name} className="chip bg-brand-50 text-brand-700 dark:bg-brand-500/15 dark:text-brand-200" title={`${f.category} · ${pct(f.confidence)}%`}>
                      {f.name}
                    </span>
                  ))}
                </div>
              )}
            </div>
            <div>
              <p className="flex items-center gap-1 text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                <Variable className="h-3.5 w-3.5" /> Environment variables referenced
              </p>
              {(d.env_vars ?? []).length === 0 ? (
                <p className="mt-1 text-sm text-slate-500">No environment variables referenced in code.</p>
              ) : (
                <div className="mt-1.5 flex flex-wrap gap-1.5">
                  {(d.env_vars ?? []).slice(0, 30).map((v) => (
                    <span key={v} className="mono chip bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300">{v}</span>
                  ))}
                  {(d.env_vars ?? []).length > 30 && <span className="text-xs text-slate-500">+{(d.env_vars ?? []).length - 30} more</span>}
                </div>
              )}
            </div>
          </div>
        </div>

        <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <Fact icon={<FileText className="h-3.5 w-3.5" />} label="Manifests" value={(d.manifests_found ?? []).join(', ') || 'None'} mono />
          <Fact icon={<FileText className="h-3.5 w-3.5" />} label="Lockfiles" value={(d.lockfiles ?? []).join(', ') || 'None'} mono />
          <Fact
            icon={<FolderTree className="h-3.5 w-3.5" />}
            label="Structure"
            value={`${d.structure.file_count} files · ${d.structure.dir_count} folders${d.structure.truncated ? ' (partial)' : ''}`}
          />
          <Fact
            icon={<FolderTree className="h-3.5 w-3.5" />}
            label="Top-level entries"
            value={d.structure.top_level.slice(0, 8).map((e) => `${e.name}${e.type === 'dir' ? '/' : ''}`).join(', ') || 'Empty folder'}
            mono
          />
        </div>
      </section>

      <section className="card p-4">
        <h3 className="flex items-center gap-2 text-base font-semibold text-slate-900 dark:text-white">
          <BookOpen className="h-4 w-4" /> Configuration status
        </h3>
        <div className="mt-3 grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
          <StatusRow ok={Boolean((d.documentation as Record<string, unknown>)?.readme)} label="README" detail={(d.documentation as Record<string, unknown>)?.readme ? 'Present' : 'Missing'} />
          <StatusRow ok={d.tests.has_tests} label="Tests" detail={d.tests.has_tests ? `${d.tests.test_files} test file(s)` : 'No test folder detected'} />
          <StatusRow ok={Object.values(d.ci).some(Boolean)} label="CI" detail={Object.keys(d.ci).filter((k) => d.ci[k]).join(', ') || 'No CI config'} />
          <StatusRow ok={d.gitignore.present} label=".gitignore" detail={d.gitignore.present ? `${d.gitignore.entries_count} entries${d.gitignore.covers_env ? ', covers .env' : ', does NOT cover .env'}` : 'Missing'} />
          <StatusRow
            ok={d.env_files.present.length === 0 && (d.env_files.tracked ?? []).length === 0}
            label="Environment files"
            detail={
              d.env_files.present.length === 0
                ? d.env_files.examples.length > 0
                  ? `Examples only: ${d.env_files.examples.join(', ')}`
                  : 'None on disk'
                : `On disk: ${d.env_files.present.join(', ')}${(d.env_files.tracked ?? []).length > 0 ? ` · tracked by Git: ${(d.env_files.tracked ?? []).join(', ')}` : ''}`
            }
          />
          <StatusRow ok={d.git.is_repo} label="Git" detail={d.git.is_repo ? `${d.git.branch ?? 'detached'}${d.git.dirty ? ` · ${d.git.changes} uncommitted change(s)` : ' · clean'}` : 'Not initialized'} />
        </div>
      </section>

      {d.config_issues.length > 0 && (
        <section className="card p-4">
          <h3 className="flex items-center gap-2 text-base font-semibold text-slate-900 dark:text-white">
            <AlertTriangle className="h-4 w-4 text-amber-500" /> Detected issues ({d.config_issues.length})
          </h3>
          <ul className="mt-2 space-y-1.5">
            {d.config_issues.map((issue) => (
              <li key={issue.code} className="flex items-start gap-2 text-sm">
                <span className={`chip mt-0.5 shrink-0 ${issue.severity === 'critical' ? 'bg-rose-100 text-rose-700 dark:bg-rose-500/15 dark:text-rose-300' : issue.severity === 'warning' ? 'bg-amber-100 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300' : 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300'}`}>
                  {issue.severity}
                </span>
                <span className="text-slate-700 dark:text-slate-300">{issue.message}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="card p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="flex items-center gap-2 text-base font-semibold text-slate-900 dark:text-white">
            <Pencil className="h-4 w-4" /> Detection overrides
          </h3>
          {!editing && (
            <div className="flex gap-2">
              <button className="btn-secondary text-sm" onClick={startEdit}>
                <Pencil className="h-3.5 w-3.5" /> Edit
              </button>
              {hasOverrides && (
                <button className="btn-ghost text-sm" onClick={clearOverrides} disabled={busy !== null}>
                  {busy === 'clear' ? <Spinner /> : <X className="h-3.5 w-3.5" />} Clear
                </button>
              )}
            </div>
          )}
        </div>
        {!editing ? (
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
            {hasOverrides
              ? `Manual overrides are active${project.overrides.notes ? `: ${project.overrides.notes}` : '.'}`
              : 'Trust the automatic detection? You can override the language, frameworks or dependency managers here — overrides survive re-scans.'}
          </p>
        ) : (
          <form onSubmit={saveOverrides} className="mt-3 space-y-3">
            <div className="grid gap-3 sm:grid-cols-3">
              <label className="block">
                <span className="label">Primary language</span>
                <input className="field" value={language} onChange={(e) => setLanguage(e.target.value)} placeholder={d.primary_language ?? 'e.g. Python'} />
              </label>
              <label className="block">
                <span className="label">Frameworks (comma separated)</span>
                <input className="field" value={frameworks} onChange={(e) => setFrameworks(e.target.value)} placeholder="FastAPI, React" />
              </label>
              <label className="block">
                <span className="label">Dependency managers (comma separated)</span>
                <input className="field" value={managers} onChange={(e) => setManagers(e.target.value)} placeholder="pip, npm" />
              </label>
            </div>
            <label className="block">
              <span className="label">Notes</span>
              <textarea className="field min-h-[60px]" value={notes} onChange={(e) => setNotes(e.target.value)} maxLength={1000} placeholder="Why these overrides are needed…" />
            </label>
            <div className="flex flex-wrap gap-2">
              <button className="btn-primary" type="submit" disabled={busy !== null}>
                {busy === 'overrides' ? <Spinner /> : <Check className="h-4 w-4" />} Save overrides
              </button>
              <button className="btn-secondary" type="button" onClick={() => setEditing(false)} disabled={busy !== null}>
                Cancel
              </button>
            </div>
          </form>
        )}
      </section>

      <div className="grid gap-5 lg:grid-cols-[260px_1fr]">
        <section className="card flex flex-col items-center p-4 text-center">
          <h3 className="text-base font-semibold text-slate-900 dark:text-white">Project health</h3>
          <div className="mt-3">
            <ScoreRing score={completeness.score} showGrade size={84} />
          </div>
          <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">
            {completeness.counts.present ?? 0} of {completeness.counts.applicable ?? 0} checks present
          </p>
          <button className="btn-secondary mt-3 w-full" onClick={onOpenHealth}>
            View health details
          </button>
        </section>

        <section className="card p-4">
          <h3 className="flex items-center gap-2 text-base font-semibold text-slate-900 dark:text-white">
            <Sparkles className="h-4 w-4" /> Recommendations
          </h3>
          {recsLoading ? (
            <div className="mt-3 flex items-center gap-2 text-sm text-slate-500"><Spinner /> Building recommendations…</div>
          ) : recs.length === 0 ? (
            <p className="mt-2 text-sm text-emerald-700 dark:text-emerald-400">Nothing to improve right now — the detected project setup looks complete.</p>
          ) : (
            <ul className="mt-2 divide-y divide-slate-100 dark:divide-slate-800">
              {recs.map((rec) => (
                <li key={rec.id} className="flex flex-wrap items-start gap-3 py-2.5">
                  <span className={`chip mt-0.5 capitalize ${PRIORITY_STYLES[rec.priority] ?? PRIORITY_STYLES.low}`}>{rec.priority}</span>
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-medium text-slate-900 dark:text-white">{rec.title}</p>
                    <p className="text-xs text-slate-500 dark:text-slate-400">{rec.detail}</p>
                  </div>
                  {rec.auto ? (
                    <button className="btn-secondary text-xs" onClick={() => runRecommendation(rec)} disabled={busy !== null}>
                      {busy === rec.id ? <Spinner className="h-3.5 w-3.5" /> : <Sparkles className="h-3.5 w-3.5" />}
                      {rec.auto === 'git_init' ? 'Initialize Git' : 'Preview & fix'}
                    </button>
                  ) : (
                    <span className="chip bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400">Manual step</span>
                  )}
                </li>
              ))}
            </ul>
          )}
          <button className="btn-ghost mt-2 text-xs" onClick={() => loadRecs()} disabled={recsLoading}>
            <RefreshCw className="h-3.5 w-3.5" /> Refresh suggestions
          </button>
        </section>
      </div>
    </div>
  );
}

function Fact({ icon, label, value, hint, mono = false }: { icon: ReactNode; label: string; value: string; hint?: string; mono?: boolean }) {
  return (
    <div className="rounded-xl border border-slate-200 p-3 dark:border-slate-800">
      <dt className="flex items-center gap-1.5 text-xs font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">
        {icon} {label}
      </dt>
      <dd className={`mt-1 break-words text-sm font-medium text-slate-800 dark:text-slate-100 ${mono ? 'mono text-xs' : ''}`}>{value}</dd>
      {hint && <dd className="text-xs text-slate-500 dark:text-slate-400">{hint}</dd>}
    </div>
  );
}

function StatusRow({ ok, label, detail }: { ok: boolean; label: string; detail: string }) {
  return (
    <div className="flex items-start gap-2 rounded-xl border border-slate-200 p-2.5 dark:border-slate-800">
      <span className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full ${ok ? 'bg-emerald-100 text-emerald-600 dark:bg-emerald-500/15 dark:text-emerald-400' : 'bg-amber-100 text-amber-700 dark:bg-amber-500/15 dark:text-amber-300'}`}>
        {ok ? <Check className="h-3 w-3" /> : <AlertTriangle className="h-3 w-3" />}
      </span>
      <div className="min-w-0">
        <p className="text-sm font-medium text-slate-800 dark:text-slate-100">{label}</p>
        <p className="break-words text-xs text-slate-500 dark:text-slate-400">{detail}</p>
      </div>
    </div>
  );
}
