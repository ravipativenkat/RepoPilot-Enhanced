import { useEffect, useMemo, useState } from 'react';
import { AlertTriangle, CheckCircle2, FileDiff, FileText, MinusCircle } from 'lucide-react';
import { api, errorMessage } from '../lib/api';
import type { Plan } from '../lib/types';
import { ErrorBanner, Modal, Spinner } from './ui';

export const PLAN_KIND_LABELS: Record<string, string> = {
  gitignore: '.gitignore',
  readme: 'README.md',
  contributing: 'CONTRIBUTING.md',
  license: 'LICENSE',
  env_example: '.env.example',
  bundle: 'Project starter bundle',
};

export interface ApplyResult {
  path: string;
  result: string;
  message?: string;
}

const ACTION_STYLES: Record<string, { label: string; className: string }> = {
  create: { label: 'Create', className: 'bg-emerald-100 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300' },
  update: { label: 'Update', className: 'bg-amber-100 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300' },
  unchanged: { label: 'Unchanged', className: 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300' },
};

export default function PlanPreviewModal({
  projectId,
  plan,
  onClose,
  onPlanChange,
  onApplied,
}: {
  projectId: number;
  plan: Plan | null;
  onClose: () => void;
  onPlanChange: (plan: Plan) => void;
  onApplied: (results: ApplyResult[]) => void;
}) {
  const [views, setViews] = useState<Record<string, 'content' | 'diff'>>({});
  const [replanning, setReplanning] = useState<string | null>(null);
  const [applying, setApplying] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setViews({});
    setError(null);
  }, [plan?.id]);

  const approvedCount = useMemo(
    () => (plan ? plan.files.filter((f) => f.approved && f.action !== 'unchanged').length : 0),
    [plan],
  );

  if (!plan) return null;

  const title = `Preview: ${PLAN_KIND_LABELS[plan.kind] ?? plan.kind}`;

  async function toggleOverwrite(path: string, currentlyApproved: boolean) {
    if (!plan) return;
    const current: string[] = Array.isArray(plan.options?.overwrite_files) ? plan.options.overwrite_files : [];
    const next = currentlyApproved ? current.filter((p) => p !== path) : Array.from(new Set([...current, path]));
    setReplanning(path);
    setError(null);
    try {
      const fresh = await api.post<Plan>(`/projects/${projectId}/plans`, {
        kind: plan.kind,
        options: { ...plan.options, overwrite_files: next },
      });
      onPlanChange(fresh);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setReplanning(null);
    }
  }

  async function apply() {
    if (!plan) return;
    setApplying(true);
    setError(null);
    try {
      const result = await api.post<{ plan: Plan; results: ApplyResult[] }>(`/plans/${plan.id}/apply`, { confirm: true });
      onApplied(result.results ?? []);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setApplying(false);
    }
  }

  return (
    <Modal
      open
      wide
      title={title}
      onClose={() => {
        if (!applying) onClose();
      }}
      footer={
        <>
          <span className="mr-auto text-xs text-slate-500 dark:text-slate-400">
            {approvedCount === 0 ? 'Nothing approved to apply.' : `${approvedCount} file(s) will be written to your project.`}
          </span>
          <button className="btn-secondary" onClick={onClose} disabled={applying}>Cancel</button>
          <button className="btn-primary" onClick={apply} disabled={applying || approvedCount === 0 || replanning !== null}>
            {applying ? <Spinner /> : <CheckCircle2 className="h-4 w-4" />}
            Apply {approvedCount > 0 ? `${approvedCount} file(s)` : ''}
          </button>
        </>
      }
    >
      <div className="space-y-3">
        <ErrorBanner message={error} onDismiss={() => setError(null)} />
        <p className="text-sm text-slate-600 dark:text-slate-300">
          Nothing has been written yet. Review each file below, approve any overwrites, then apply. Existing files you do not approve are skipped.
        </p>

        {plan.files.map((file) => {
          const action = ACTION_STYLES[file.action] ?? ACTION_STYLES.unchanged;
          const view = views[file.path] ?? (file.action === 'update' && file.diff ? 'diff' : 'content');
          const canShowDiff = Boolean(file.diff);
          return (
            <div key={file.path} className="rounded-xl border border-slate-200 dark:border-slate-800">
              <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 p-3 dark:border-slate-800">
                <span className={`chip ${action.className}`}>{action.label}</span>
                <span className="mono min-w-0 flex-1 truncate text-sm font-semibold text-slate-900 dark:text-white">{file.path}</span>
                {canShowDiff && (
                  <div className="inline-flex overflow-hidden rounded-lg border border-slate-200 text-xs dark:border-slate-700">
                    <button
                      type="button"
                      className={`inline-flex items-center gap-1 px-2 py-1 ${view === 'content' ? 'bg-brand-600 text-white' : 'text-slate-600 dark:text-slate-300'}`}
                      onClick={() => setViews((v) => ({ ...v, [file.path]: 'content' }))}
                    >
                      <FileText className="h-3.5 w-3.5" /> Content
                    </button>
                    <button
                      type="button"
                      className={`inline-flex items-center gap-1 px-2 py-1 ${view === 'diff' ? 'bg-brand-600 text-white' : 'text-slate-600 dark:text-slate-300'}`}
                      onClick={() => setViews((v) => ({ ...v, [file.path]: 'diff' }))}
                    >
                      <FileDiff className="h-3.5 w-3.5" /> Diff
                    </button>
                  </div>
                )}
              </div>

              <div className="space-y-2 p-3">
                {file.action === 'unchanged' ? (
                  <p className="flex items-center gap-2 text-sm text-slate-500 dark:text-slate-400">
                    <MinusCircle className="h-4 w-4" /> {file.reason || 'Already up to date.'} Nothing to change.
                  </p>
                ) : file.action === 'update' ? (
                  <label className="flex items-start gap-2 rounded-lg bg-amber-50 p-2.5 text-sm text-amber-900 dark:bg-amber-500/10 dark:text-amber-200">
                    <input
                      type="checkbox"
                      className="mt-0.5 h-4 w-4 accent-brand-600"
                      checked={file.approved}
                      disabled={replanning !== null}
                      onChange={() => toggleOverwrite(file.path, file.approved)}
                    />
                    <span className="flex-1">
                      <span className="font-medium">
                        {file.approved ? 'Overwrite approved' : 'Overwrite not approved — this file will be skipped'}
                      </span>
                      {file.reason && <span className="block text-xs opacity-80">{file.reason}</span>}
                    </span>
                    {replanning === file.path && <Spinner className="h-4 w-4" />}
                  </label>
                ) : (
                  file.reason && (
                    <p className="flex items-start gap-1.5 text-xs text-slate-500 dark:text-slate-400">
                      <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" /> {file.reason}
                    </p>
                  )
                )}

                {view === 'diff' && canShowDiff ? (
                  <pre className="mono max-h-80 overflow-auto rounded-lg bg-slate-950 p-3 text-xs leading-relaxed text-slate-100">
                    {file.diff.split('\n').map((line, i) => (
                      <span
                        key={i}
                        className={`block ${line.startsWith('+') && !line.startsWith('+++') ? 'text-emerald-300' : line.startsWith('-') && !line.startsWith('---') ? 'text-rose-300' : line.startsWith('@@') ? 'text-sky-300' : ''}`}
                      >
                        {line || ' '}
                      </span>
                    ))}
                  </pre>
                ) : (
                  <pre className="mono max-h-80 overflow-auto whitespace-pre-wrap break-words rounded-lg bg-slate-100 p-3 text-xs text-slate-700 dark:bg-slate-800 dark:text-slate-200">
                    {file.content || '(empty file)'}
                  </pre>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </Modal>
  );
}
