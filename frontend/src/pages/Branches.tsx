import { useCallback, useEffect, useState } from 'react';
import { ArrowDownToLine, ArrowUpRight, GitBranch, GitPullRequest, GitMerge, Plus, RefreshCw, ShieldCheck } from 'lucide-react';
import { api, errorMessage } from '../lib/api';
import type { GitHubStatus, GitStatus, ProjectSummary } from '../lib/types';
import { Chip, EmptyState, ErrorBanner, LoadingBlock, PageHeader, Spinner, useToast } from '../components/ui';

type BranchView = { is_repo: boolean; current_branch: string | null; branches: string[] };
type PullRequest = { number: number; title: string; state: string; draft: boolean; html_url: string; created_at: string; updated_at: string; head_branch: string; head_sha: string; head_user: string | null; base_branch: string; mergeable: boolean | null };
type PullDetails = { number: number; mergeable: boolean | null; mergeable_state: string | null; checks_status: string; checks: { name: string; status: string; conclusion: string | null; html_url: string | null }[]; reviews: { user: string | null; state: string; submitted_at: string | null; html_url: string | null }[]; comments: { user: string | null; body: string; path: string | null; line: number | null; html_url: string | null; created_at: string | null }[] };
type Review = { status: string; summary: string; conflicts: string[]; overlapping_files: string[]; missing_relative_imports: { file_path: string; line: number; reference: string }[]; dirty_files: string[]; note: string };

export default function BranchesPage() {
  const toast = useToast();
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [projectId, setProjectId] = useState<number | ''>('');
  const [branches, setBranches] = useState<BranchView | null>(null);
  const [git, setGit] = useState<GitStatus | null>(null);
  const [github, setGithub] = useState<GitHubStatus | null>(null);
  const [pulls, setPulls] = useState<PullRequest[]>([]);
  const [pullDetails, setPullDetails] = useState<Record<number, PullDetails>>({});
  const [detailBusy, setDetailBusy] = useState<number | null>(null);
  const [review, setReview] = useState<Review | null>(null);
  const [base, setBase] = useState('');
  const [head, setHead] = useState('');
  const [newBranch, setNewBranch] = useState('');
  const [prTitle, setPrTitle] = useState('');
  const [prBody, setPrBody] = useState('');
  const [prHead, setPrHead] = useState('');
  const [prBase, setPrBase] = useState('');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.get<{ projects: ProjectSummary[] }>('/projects')
      .then((data) => { setProjects(data.projects); if (data.projects.length) setProjectId(data.projects[0].id); })
      .catch((err) => setError(errorMessage(err)))
      .finally(() => setLoading(false));
  }, []);

  const refresh = useCallback(async () => {
    if (!projectId) return;
    setBusy('refresh');
    try {
      const [branchData, gitData, githubData] = await Promise.all([
        api.get<BranchView>(`/projects/${projectId}/integration/branches`),
        api.get<GitStatus>(`/projects/${projectId}/git/status`),
        api.get<GitHubStatus>('/github/status'),
      ]);
      setBranches(branchData);
      setGit(gitData);
      setGithub(githubData);
      if (branchData.current_branch) {
        setBase((value) => value || branchData.current_branch || '');
        setPrBase((value) => value || branchData.current_branch || '');
      }
      if (githubData.authenticated) {
        try {
          const response = await api.get<{ pull_requests: PullRequest[] }>(`/projects/${projectId}/github/pulls`);
          setPulls(response.pull_requests);
        } catch (err) {
          setPulls([]);
          setError(errorMessage(err));
        }
      } else setPulls([]);
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy('');
    }
  }, [projectId]);

  useEffect(() => { refresh(); }, [refresh]);

  async function branchAction(action: 'create' | 'switch', name: string) {
    if (!projectId || !name.trim()) return;
    const prompt = action === 'create' ? `Create local branch “${name.trim()}”?` : `Switch to local branch “${name.trim()}”?`;
    if (!window.confirm(prompt)) return;
    setBusy('branch');
    try {
      await api.post(`/projects/${projectId}/git/branch`, { action, name: name.trim(), confirm: true });
      toast('success', action === 'create' ? 'Branch created and checked out.' : 'Switched branches.');
      setNewBranch('');
      setReview(null);
      await refresh();
    } catch (err) { toast('error', errorMessage(err)); }
    finally { setBusy(''); }
  }

  async function fetchRemote() {
    if (!projectId || !git?.remotes.length) return;
    const remote = git.remotes[0].name;
    if (!window.confirm(`Fetch and prune tracking branches from “${remote}”?`)) return;
    setBusy('fetch');
    try {
      await api.post(`/projects/${projectId}/git/fetch`, { remote, confirm: true });
      toast('success', `Fetched branches from ${remote}.`);
      await refresh();
    } catch (err) { toast('error', errorMessage(err)); }
    finally { setBusy(''); }
  }

  async function runReview() {
    if (!projectId || !base || !head) return;
    setBusy('review');
    try {
      setReview(await api.post<Review>(`/projects/${projectId}/integration/review`, { base_branch: base, contributor_branch: head }));
    } catch (err) { toast('error', errorMessage(err)); }
    finally { setBusy(''); }
  }

  async function createPullRequest() {
    if (!projectId || !prTitle.trim() || !prHead || !prBase) return;
    if (!window.confirm(`Create a real GitHub pull request from “${prHead}” into “${prBase}”? The head branch must already be pushed.`)) return;
    setBusy('pull');
    try {
      const pull = await api.post<PullRequest>(`/projects/${projectId}/github/pulls`, {
        title: prTitle.trim(), body: prBody.trim(), head_branch: prHead, base_branch: prBase, draft: false, confirm: true,
      });
      toast('success', `Pull request #${pull.number} created.`);
      setPrTitle(''); setPrBody('');
      await refresh();
      if (pull.html_url) window.open(pull.html_url, '_blank', 'noopener,noreferrer');
    } catch (err) { toast('error', errorMessage(err)); }
    finally { setBusy(''); }
  }

  async function togglePullDetails(number: number) {
    if (pullDetails[number]) {
      setPullDetails((items) => { const next = { ...items }; delete next[number]; return next; });
      return;
    }
    if (!projectId) return;
    setDetailBusy(number);
    try {
      const details = await api.get<PullDetails>(`/projects/${projectId}/github/pulls/${number}`);
      setPullDetails((items) => ({ ...items, [number]: details }));
    } catch (err) { toast('error', errorMessage(err)); }
    finally { setDetailBusy(null); }
  }

  if (loading) return <LoadingBlock label="Loading repositories…" />;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Branches & pull requests"
        subtitle="Create and switch branches, inspect merge risk, and open pull requests with your connected GitHub account."
        actions={<button className="btn-secondary" onClick={refresh} disabled={!projectId || busy !== ''}>{busy === 'refresh' ? <Spinner /> : <RefreshCw className="h-4 w-4" />} Refresh</button>}
      />
      <ErrorBanner message={error} />
      <section className="card flex flex-col gap-4 p-4 sm:flex-row sm:items-end sm:justify-between">
        <div className="min-w-0 flex-1">
          <label className="label" htmlFor="branch-project">Project</label>
          <select id="branch-project" className="field" value={projectId} onChange={(event) => { setProjectId(Number(event.target.value)); setReview(null); }}>
            {projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}
          </select>
        </div>
        <div className="flex flex-wrap gap-2 text-xs">
          <Chip tone={branches?.is_repo ? 'emerald' : 'amber'}>{branches?.is_repo ? `On ${branches.current_branch}` : 'Git repository required'}</Chip>
          <Chip tone={github?.authenticated ? 'emerald' : 'amber'}>{github?.authenticated ? `GitHub · ${github.account}` : 'Connect GitHub in Settings'}</Chip>
        </div>
      </section>

      {!projectId ? (
        <EmptyState icon={<GitBranch className="h-6 w-6" />} title="Register a project to start">
          <p>Branches and pull requests are managed for a registered local project.</p>
        </EmptyState>
      ) : !branches?.is_repo ? (
        <EmptyState icon={<GitBranch className="h-6 w-6" />} title="Initialize Git for this project">
          <p>Open the project’s Automation & Git tab, initialize a repository, then return here to manage branches.</p>
        </EmptyState>
      ) : (
        <>
          <div className="grid gap-5 xl:grid-cols-2">
            <section className="card p-5">
              <div className="mb-4 flex items-center justify-between">
                <div><h2 className="section-title">Local branches</h2><p className="section-copy">Working tree changes are never discarded by a branch switch.</p></div>
                <button className="btn-secondary !px-3" onClick={fetchRemote} disabled={!git?.remotes.length || busy !== ''}>{busy === 'fetch' ? <Spinner /> : <ArrowDownToLine className="h-4 w-4" />} Fetch</button>
              </div>
              <div className="flex gap-2">
                <input className="field" value={newBranch} onChange={(event) => setNewBranch(event.target.value)} placeholder="feature/your-work" aria-label="New branch name" />
                <button className="btn-primary shrink-0" onClick={() => branchAction('create', newBranch)} disabled={!newBranch.trim() || busy !== ''}>{busy === 'branch' ? <Spinner /> : <Plus className="h-4 w-4" />} Create</button>
              </div>
              <ul className="mt-4 divide-y divide-slate-100 dark:divide-slate-800">
                {(branches.branches ?? []).map((branch) => (
                  <li key={branch} className="flex items-center gap-3 py-3 first:pt-0 last:pb-0">
                    <GitBranch className="h-4 w-4 shrink-0 text-brand-500" />
                    <span className="mono min-w-0 flex-1 truncate text-slate-700 dark:text-slate-200">{branch}</span>
                    {branch === branches.current_branch ? <Chip tone="brand">Current</Chip> : <button className="btn-ghost !px-2 !py-1 text-xs" onClick={() => branchAction('switch', branch)} disabled={busy !== ''}>Switch</button>}
                  </li>
                ))}
              </ul>
              {git?.remotes.length ? <p className="mt-4 truncate text-xs text-slate-500 dark:text-slate-400">Remote: <span className="mono">{git.remotes[0].url}</span></p> : <p className="mt-4 text-xs text-amber-700 dark:text-amber-300">No remote is configured. Add one in Automation & Git or publish this project to GitHub.</p>}
            </section>

            <section className="card p-5">
              <div className="mb-4 flex items-center gap-2"><ShieldCheck className="h-4 w-4 text-brand-500" /><div><h2 className="section-title">Integration review</h2><p className="section-copy">Read-only merge preview with conflicts, changed-file overlap and missing imports.</p></div></div>
              <div className="grid gap-3 sm:grid-cols-2">
                <div><label className="label" htmlFor="base-branch">Base branch</label><select id="base-branch" className="field" value={base} onChange={(event) => setBase(event.target.value)}>{branches.branches.map((item) => <option key={item}>{item}</option>)}</select></div>
                <div><label className="label" htmlFor="head-branch">Contributor branch</label><select id="head-branch" className="field" value={head} onChange={(event) => setHead(event.target.value)}><option value="">Choose a branch</option>{branches.branches.filter((item) => item !== base).map((item) => <option key={item}>{item}</option>)}</select></div>
              </div>
              <button className="btn-primary mt-3" onClick={runReview} disabled={!head || busy !== ''}>{busy === 'review' ? <Spinner /> : <GitMerge className="h-4 w-4" />} Review integration</button>
              {review && <div className="mt-4 rounded-xl border border-slate-200 bg-slate-50 p-4 dark:border-slate-800 dark:bg-slate-950/60">
                <Chip tone={review.status === 'blocked' ? 'amber' : 'emerald'}>{review.status.replace(/_/g, ' ')}</Chip>
                <p className="mt-2 text-sm text-slate-700 dark:text-slate-200">{review.summary}</p>
                {review.conflicts.length > 0 && <ReviewList title="Merge conflicts" items={review.conflicts} />}
                {review.overlapping_files.length > 0 && <ReviewList title="Changed on both branches" items={review.overlapping_files} />}
                {review.missing_relative_imports.length > 0 && <ReviewList title="Missing imports" items={review.missing_relative_imports.map((item) => `${item.file_path}:${item.line} → ${item.reference}`)} />}
                {review.dirty_files.length > 0 && <ReviewList title="Uncommitted local files" items={review.dirty_files} />}
                <p className="mt-3 text-xs text-slate-500 dark:text-slate-400">{review.note}</p>
              </div>}
            </section>
          </div>

          <section className="card p-5">
            <div className="mb-4 flex items-center justify-between gap-3"><div><h2 className="section-title">Open pull requests</h2><p className="section-copy">Review GitHub-hosted collaboration and CI status from this workspace.</p></div><span className="chip bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300">{pulls.length} open</span></div>
            {!github?.authenticated ? <EmptyState icon={<GitPullRequest className="h-6 w-6" />} title="Connect your GitHub account">
              <p>Use the GitHub connection card in Settings, then refresh this page to list pull requests.</p>
            </EmptyState> : pulls.length === 0 ? <EmptyState icon={<GitPullRequest className="h-6 w-6" />} title="No open pull requests"><p>Push a feature branch and create a pull request below.</p></EmptyState> : (
              <div className="divide-y divide-slate-100 dark:divide-slate-800">
                {pulls.map((pull) => <article key={pull.number} className="py-4 first:pt-0 last:pb-0">
                  <div className="flex flex-col gap-3 md:flex-row md:items-center">
                  <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-brand-600 dark:bg-brand-500/15 dark:text-brand-300"><GitPullRequest className="h-5 w-5" /></div>
                  <div className="min-w-0 flex-1"><a href={pull.html_url} target="_blank" rel="noreferrer" className="text-sm font-semibold text-slate-900 hover:text-brand-600 dark:text-white dark:hover:text-brand-300">#{pull.number} {pull.title}</a><p className="mono mt-1 truncate text-xs text-slate-500 dark:text-slate-400">{pull.head_branch} → {pull.base_branch}{pull.head_user ? ` · ${pull.head_user}` : ''}</p></div>
                  <div className="flex flex-wrap items-center gap-2"><Chip tone={pull.draft ? 'amber' : 'emerald'}>{pull.draft ? 'Draft' : pull.state}</Chip><button className="btn-secondary !px-2.5 !py-1.5 text-xs" onClick={() => togglePullDetails(pull.number)} disabled={detailBusy !== null}>{detailBusy === pull.number ? <Spinner className="h-3.5 w-3.5" /> : <ShieldCheck className="h-3.5 w-3.5" />}{pullDetails[pull.number] ? 'Hide review' : 'Checks & reviews'}</button><a href={pull.html_url} target="_blank" rel="noreferrer" className="btn-ghost !p-2" aria-label={`Open pull request ${pull.number}`}><ArrowUpRight className="h-4 w-4" /></a></div>
                  </div>
                  {pullDetails[pull.number] && <div className="mt-3 grid gap-4 rounded-xl border border-slate-200 bg-slate-50 p-4 dark:border-slate-800 dark:bg-slate-950/60 md:grid-cols-3">
                    <div><div className="text-xs font-semibold uppercase tracking-wide text-slate-500">Merge readiness</div><p className="mt-1 text-sm font-semibold capitalize text-slate-800 dark:text-slate-100">{pullDetails[pull.number].mergeable === false ? 'Blocked by merge conflict' : pullDetails[pull.number].mergeable === true ? `Mergeable · ${pullDetails[pull.number].mergeable_state ?? 'ready'}` : 'GitHub is calculating mergeability'}</p></div>
                    <div><div className="text-xs font-semibold uppercase tracking-wide text-slate-500">Checks</div><p className="mt-1 text-sm font-semibold capitalize text-slate-800 dark:text-slate-100">{pullDetails[pull.number].checks_status.replace(/_/g, ' ')}</p>{pullDetails[pull.number].checks.length > 0 && <ul className="mt-2 space-y-1">{pullDetails[pull.number].checks.map((check, index) => <li key={`${check.name}-${index}`} className="flex items-center justify-between gap-2 text-xs"><span className="truncate text-slate-600 dark:text-slate-300">{check.name}</span><span className={check.conclusion === 'success' ? 'text-emerald-600 dark:text-emerald-300' : check.status !== 'completed' ? 'text-amber-700 dark:text-amber-300' : 'text-rose-600 dark:text-rose-300'}>{check.conclusion ?? check.status}</span></li>)}</ul>}</div>
                    <div><div className="text-xs font-semibold uppercase tracking-wide text-slate-500">Latest reviews</div>{pullDetails[pull.number].reviews.length ? <ul className="mt-2 space-y-1">{pullDetails[pull.number].reviews.slice(-5).reverse().map((review, index) => <li key={`${review.user}-${index}`} className="flex items-center justify-between gap-2 text-xs"><span className="truncate text-slate-600 dark:text-slate-300">@{review.user ?? 'reviewer'}</span><span className="capitalize text-slate-700 dark:text-slate-200">{review.state.toLowerCase().replace(/_/g, ' ')}</span></li>)}</ul> : <p className="mt-2 text-xs text-slate-500">No submitted reviews yet.</p>}</div>
                    {pullDetails[pull.number].comments.length > 0 && <div className="md:col-span-3"><div className="text-xs font-semibold uppercase tracking-wide text-slate-500">Review comments</div><ul className="mt-2 space-y-2">{pullDetails[pull.number].comments.slice(0, 5).map((comment, index) => <li key={`${comment.created_at}-${index}`} className="rounded-lg bg-white p-3 text-xs dark:bg-slate-900"><div className="mb-1 flex flex-wrap items-center gap-2 font-semibold text-slate-700 dark:text-slate-200">@{comment.user ?? 'reviewer'}{comment.path && <span className="mono font-normal text-slate-400">{comment.path}{comment.line ? `:${comment.line}` : ''}</span>}</div><p className="whitespace-pre-wrap break-words text-slate-600 dark:text-slate-300">{comment.body}</p></li>)}</ul></div>}
                  </div>}
                </article>)}
              </div>
            )}
            {github?.authenticated && branches.branches.length > 0 && <div className="mt-6 border-t border-slate-200 pt-5 dark:border-slate-800">
              <h3 className="text-sm font-semibold text-slate-900 dark:text-white">Create pull request</h3>
              <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">The feature branch must already be pushed to the linked GitHub repository.</p>
              <div className="mt-3 grid gap-3 md:grid-cols-2"><div><label className="label" htmlFor="pr-title">Title</label><input id="pr-title" className="field" value={prTitle} onChange={(event) => setPrTitle(event.target.value)} placeholder="Add feature or fix" /></div><div className="grid gap-3 sm:grid-cols-2"><div><label className="label" htmlFor="pr-head">Head branch</label><select id="pr-head" className="field" value={prHead} onChange={(event) => setPrHead(event.target.value)}><option value="">Choose branch</option>{branches.branches.filter((item) => item !== prBase).map((item) => <option key={item}>{item}</option>)}</select></div><div><label className="label" htmlFor="pr-base">Base branch</label><select id="pr-base" className="field" value={prBase} onChange={(event) => setPrBase(event.target.value)}>{branches.branches.map((item) => <option key={item}>{item}</option>)}</select></div></div></div>
              <label className="label mt-3" htmlFor="pr-body">Description</label><textarea id="pr-body" className="field min-h-24 resize-y" value={prBody} onChange={(event) => setPrBody(event.target.value)} placeholder="Summarize the change and any review notes." />
              <button className="btn-primary mt-3" onClick={createPullRequest} disabled={!prTitle.trim() || !prHead || !prBase || busy !== ''}>{busy === 'pull' ? <Spinner /> : <GitPullRequest className="h-4 w-4" />} Create pull request</button>
            </div>}
          </section>
        </>
      )}
    </div>
  );
}

function ReviewList({ title, items }: { title: string; items: string[] }) {
  return <div className="mt-3"><div className="text-xs font-semibold text-slate-700 dark:text-slate-200">{title}</div><ul className="mt-1 space-y-1">{items.map((item) => <li key={item} className="mono break-all text-xs text-amber-800 dark:text-amber-200">{item}</li>)}</ul></div>;
}
