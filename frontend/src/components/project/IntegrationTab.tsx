import { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, GitBranch, GitMerge, RefreshCw, ShieldCheck } from 'lucide-react';
import { api, errorMessage } from '../../lib/api';
import type { IntegrationReview } from '../../lib/types';
import { ErrorBanner, LoadingBlock, Spinner, useToast } from '../ui';

interface BranchesView {
  is_repo: boolean;
  current_branch: string | null;
  branches: string[];
}

export default function IntegrationTab({ projectId, refreshKey }: { projectId: number; refreshKey: number }) {
  const toast = useToast();
  const [branches, setBranches] = useState<BranchesView | null>(null);
  const [base, setBase] = useState('');
  const [contributor, setContributor] = useState('');
  const [result, setResult] = useState<IntegrationReview | null>(null);
  const [loading, setLoading] = useState(true);
  const [reviewing, setReviewing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadBranches = useCallback(async () => {
    try {
      const data = await api.get<BranchesView>(`/projects/${projectId}/integration/branches`);
      setBranches(data);
      setBase((current) => current || data.current_branch || data.branches[0] || '');
      setContributor((current) => current || data.branches.find((branch) => branch !== data.current_branch) || '');
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  useEffect(() => { loadBranches(); }, [loadBranches, refreshKey]);

  async function runReview() {
    setReviewing(true);
    setError(null);
    try {
      const data = await api.post<IntegrationReview>(`/projects/${projectId}/integration/review`, {
        base_branch: base,
        contributor_branch: contributor,
      });
      setResult(data);
      toast(data.status === 'blocked' ? 'error' : 'success', data.summary);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setReviewing(false);
    }
  }

  if (loading) return <LoadingBlock label="Loading local branches…" />;

  return (
    <div className="space-y-5">
      <ErrorBanner message={error} onDismiss={() => setError(null)} />
      <section className="card p-5">
        <div className="flex items-start gap-3">
          <GitMerge className="mt-0.5 h-5 w-5 text-brand-600 dark:text-brand-300" />
          <div>
            <h2 className="text-base font-semibold text-slate-900 dark:text-white">Review teammate code before combining it</h2>
            <p className="mt-1 max-w-3xl text-sm text-slate-600 dark:text-slate-300">
              Compare a base branch with a contributor branch. RepoPilot checks merge conflicts, files changed on both branches, and unresolved relative imports in JavaScript, TypeScript and Python.
            </p>
          </div>
        </div>

        {!branches?.is_repo ? (
          <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200">
            Initialize Git for this project before reviewing branch integration.
          </div>
        ) : (
          <>
            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              <label className="text-sm font-medium text-slate-700 dark:text-slate-200">
                Base branch
                <select className="field mt-1 w-full" value={base} onChange={(event) => setBase(event.target.value)}>
                  {branches.branches.map((branch) => <option key={branch} value={branch}>{branch}</option>)}
                </select>
              </label>
              <label className="text-sm font-medium text-slate-700 dark:text-slate-200">
                Contributor branch
                <select className="field mt-1 w-full" value={contributor} onChange={(event) => setContributor(event.target.value)}>
                  <option value="">Choose a branch</option>
                  {branches.branches.filter((branch) => branch !== base).map((branch) => <option key={branch} value={branch}>{branch}</option>)}
                </select>
              </label>
            </div>
            <div className="mt-3 flex flex-wrap gap-2">
              <button className="btn-primary" onClick={runReview} disabled={reviewing || !base || !contributor || base === contributor}>
                {reviewing ? <Spinner /> : <ShieldCheck className="h-4 w-4" />} Review integration
              </button>
              <button className="btn-secondary" onClick={() => { setResult(null); loadBranches(); }} disabled={reviewing}>
                <RefreshCw className="h-4 w-4" /> Refresh branches
              </button>
            </div>
            <p className="mt-3 text-xs text-slate-500 dark:text-slate-400">
              Only local branches appear here. After a teammate pushes to GitHub, run <code className="mono">git fetch</code> in the project first.
            </p>
          </>
        )}
      </section>

      {branches?.is_repo && branches.branches.length === 1 && (
        <div className="rounded-xl border border-slate-200 bg-white p-4 text-sm text-slate-600 dark:border-slate-800 dark:bg-slate-900/60 dark:text-slate-300">
          <GitBranch className="mr-2 inline h-4 w-4" /> Only one local branch is available. Create or fetch a contributor branch to review a team integration.
        </div>
      )}

      {result && (
        <section className="card p-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h3 className="font-semibold text-slate-900 dark:text-white">{result.base_branch} ← {result.contributor_branch}</h3>
              <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">{result.summary}</p>
            </div>
            <span className={`chip capitalize ${result.status === 'blocked' ? 'bg-rose-100 text-rose-700 dark:bg-rose-500/15 dark:text-rose-300' : result.status === 'review_required' ? 'bg-amber-100 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300' : 'bg-emerald-100 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300'}`}>
              {result.status.replace(/_/g, ' ')}
            </span>
          </div>

          <div className="mt-4 grid gap-3 sm:grid-cols-3">
            <div className="rounded-xl border border-slate-200 p-3 dark:border-slate-800"><p className="text-xs text-slate-500">Base changed</p><p className="mt-1 text-lg font-semibold">{result.changed_files.base.length} files</p></div>
            <div className="rounded-xl border border-slate-200 p-3 dark:border-slate-800"><p className="text-xs text-slate-500">Contributor changed</p><p className="mt-1 text-lg font-semibold">{result.changed_files.contributor.length} files</p></div>
            <div className="rounded-xl border border-slate-200 p-3 dark:border-slate-800"><p className="text-xs text-slate-500">Worktree</p><p className="mt-1 text-lg font-semibold">{result.worktree_clean ? 'Clean' : 'Has local changes'}</p></div>
          </div>

          {result.conflicts.length > 0 && <FileList title="Merge conflicts" files={result.conflicts} tone="rose" />}
          {!result.worktree_clean && <FileList title="Uncommitted local files (not included in branch preview)" files={result.dirty_files} tone="amber" />}
          {result.overlapping_files.length > 0 && <FileList title="Changed on both branches; review together" files={result.overlapping_files} tone="amber" />}
          {result.missing_relative_imports.length > 0 && (
            <div className="mt-4">
              <h4 className="mb-2 flex items-center gap-2 text-sm font-semibold text-rose-700 dark:text-rose-300"><AlertTriangle className="h-4 w-4" /> Unresolved relative imports</h4>
              <ul className="space-y-1 rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm dark:border-rose-500/30 dark:bg-rose-500/10">
                {result.missing_relative_imports.map((item, index) => <li key={`${item.file_path}-${item.line}-${index}`}><code className="mono">{item.file_path}:{item.line}</code> imports <code className="mono">{item.reference}</code></li>)}
              </ul>
            </div>
          )}
          <details className="mt-4 rounded-xl border border-slate-200 p-3 dark:border-slate-800">
            <summary className="cursor-pointer text-sm font-semibold">Changed file lists</summary>
            <div className="mt-3 grid gap-4 sm:grid-cols-2">
              <FileList title={`${result.base_branch} files`} files={result.changed_files.base} tone="amber" />
              <FileList title={`${result.contributor_branch} files`} files={result.changed_files.contributor} tone="amber" />
            </div>
          </details>
          <p className="mt-4 text-xs text-slate-500 dark:text-slate-400">{result.note} RepoPilot does not run code or automatically merge these branches.</p>
        </section>
      )}
    </div>
  );
}

function FileList({ title, files, tone }: { title: string; files: string[]; tone: 'rose' | 'amber' }) {
  const styles = tone === 'rose'
    ? 'border-rose-200 bg-rose-50 text-rose-800 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-200'
    : 'border-amber-200 bg-amber-50 text-amber-900 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200';
  return (
    <div className="mt-4">
      <h4 className="mb-2 text-sm font-semibold text-slate-800 dark:text-slate-100">{title}</h4>
      <ul className={`space-y-1 rounded-xl border p-3 text-sm ${styles}`}>{files.map((file) => <li key={file}><code className="mono">{file}</code></li>)}</ul>
    </div>
  );
}
