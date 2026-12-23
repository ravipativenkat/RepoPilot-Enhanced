import { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import {
  Activity,
  ArrowLeft,
  FolderGit2,
  GitMerge,
  HeartPulse,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Trash2,
  Wrench,
} from 'lucide-react';
import { api, errorMessage } from '../lib/api';
import { shortPath } from '../lib/format';
import type { Plan, ProjectDetail as ProjectDetailType } from '../lib/types';
import { ErrorBanner, LoadingBlock, Modal, PageHeader, ScoreRing, SecurityStatusBadge, Spinner, useToast } from '../components/ui';
import PlanPreviewModal, { type ApplyResult } from '../components/PlanPreviewModal';
import SecurityPanel from '../components/SecurityPanel';
import AutomationTab from '../components/project/AutomationTab';
import HealthTab from '../components/project/HealthTab';
import IntegrationTab from '../components/project/IntegrationTab';
import OverviewTab from '../components/project/OverviewTab';

type TabKey = 'overview' | 'automation' | 'integration' | 'security' | 'health';
type PlanKind = 'gitignore' | 'readme' | 'contributing' | 'license' | 'env_example' | 'bundle';

const TABS: { key: TabKey; label: string; icon: typeof Activity }[] = [
  { key: 'overview', label: 'Overview', icon: Sparkles },
  { key: 'automation', label: 'Automation & Git', icon: Wrench },
  { key: 'integration', label: 'Team Integration', icon: GitMerge },
  { key: 'security', label: 'Security', icon: ShieldCheck },
  { key: 'health', label: 'Health', icon: HeartPulse },
];

export default function ProjectDetail() {
  const { projectId } = useParams();
  const navigate = useNavigate();
  const toast = useToast();
  const [searchParams, setSearchParams] = useSearchParams();
  const tabParam = searchParams.get('tab');
  const tab: TabKey = TABS.some((t) => t.key === tabParam) ? (tabParam as TabKey) : 'overview';

  const [project, setProject] = useState<ProjectDetailType | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const [busy, setBusy] = useState<string | null>(null);
  const [plan, setPlan] = useState<Plan | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);

  const load = useCallback(async () => {
    if (!projectId) return;
    try {
      const data = await api.get<ProjectDetailType>(`/projects/${projectId}`);
      setProject(data);
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    setLoading(true);
    load();
  }, [load]);

  const reload = useCallback(async () => {
    await load();
    setRefreshKey((k) => k + 1);
  }, [load]);

  function setTab(next: TabKey) {
    setSearchParams(next === 'overview' ? {} : { tab: next }, { replace: true });
  }

  const openPlan = useCallback(
    async (kind: PlanKind, options?: Record<string, unknown>) => {
      if (!projectId) return;
      const created = await api.post<Plan>(`/projects/${projectId}/plans`, { kind, options: options ?? {} });
      setPlan(created);
    },
    [projectId],
  );

  const onInitGit = useCallback(async () => {
    if (!projectId) return;
    await api.post(`/projects/${projectId}/git/init`, { default_branch: project?.default_branch || 'main', confirm: true });
    toast('success', 'Git repository initialized.');
    await reload();
  }, [projectId, project?.default_branch, reload, toast]);

  async function rescan() {
    if (!projectId) return;
    setBusy('rescan');
    try {
      const data = await api.post<ProjectDetailType>(`/projects/${projectId}/rescan`);
      setProject(data);
      setRefreshKey((k) => k + 1);
      toast('success', 'Project re-scanned.');
    } catch (err) {
      toast('error', errorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  async function removeProject() {
    if (!projectId) return;
    setBusy('delete');
    try {
      await api.del(`/projects/${projectId}`);
      toast('success', 'Project removed from RepoPilot. Files on disk were not touched.');
      navigate('/projects');
    } catch (err) {
      toast('error', errorMessage(err));
      setBusy(null);
    }
  }

  function onPlanApplied(results: ApplyResult[]) {
    const created = results.filter((r) => r.result === 'created').length;
    const updated = results.filter((r) => r.result === 'updated' || r.result === 'overwritten').length;
    const skipped = results.filter((r) => r.result === 'skipped').length;
    const failed = results.filter((r) => r.result === 'failed' || r.result === 'error').length;
    const parts = [created && `${created} created`, updated && `${updated} updated`, skipped && `${skipped} skipped`, failed && `${failed} failed`].filter(Boolean);
    toast(failed > 0 ? 'error' : 'success', `Applied: ${parts.join(', ') || 'done'}.`);
    setPlan(null);
    reload();
  }

  if (loading) return <LoadingBlock label="Loading project…" />;
  if (!project) {
    return (
      <div>
        <ErrorBanner message={error ?? 'Project not found.'} />
        <Link to="/projects" className="btn-secondary"><ArrowLeft className="h-4 w-4" /> Back to projects</Link>
      </div>
    );
  }

  const d = project.detection;

  return (
    <div>
      <PageHeader
        title={project.name}
        subtitle={project.path}
        actions={
          <>
            <button className="btn-secondary" onClick={rescan} disabled={busy !== null}>
              {busy === 'rescan' ? <Spinner /> : <RefreshCw className="h-4 w-4" />} Re-scan
            </button>
            <button className="btn-ghost text-rose-600 dark:text-rose-400" onClick={() => setConfirmDelete(true)}>
              <Trash2 className="h-4 w-4" /> Remove
            </button>
          </>
        }
      />

      <div className="-mt-3 mb-5 flex flex-wrap items-center gap-2">
        {d.primary_language && <span className="chip bg-brand-50 text-brand-700 dark:bg-brand-500/15 dark:text-brand-200">{d.primary_language}</span>}
        {project.is_git_repo ? (
          <span className="chip bg-emerald-100 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300">
            <FolderGit2 className="mr-1 inline h-3 w-3" /> {project.default_branch || 'git'}
          </span>
        ) : (
          <span className="chip bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300">Not a Git repo</span>
        )}
        <SecurityStatusBadge status={project.security.status} />
        <span className="inline-flex items-center gap-1.5 text-xs text-slate-500 dark:text-slate-400">
          <ScoreRing score={project.readiness_score} size={28} stroke={3} /> Readiness
        </span>
        <span className="text-xs text-slate-400 dark:text-slate-500">· {shortPath(project.path, 48)}</span>
        {error && (
          <span className="w-full">
            <ErrorBanner message={error} onDismiss={() => setError(null)} />
          </span>
        )}
      </div>

      <div className="mb-5 flex gap-1 overflow-x-auto rounded-xl border border-slate-200 bg-white p-1 dark:border-slate-800 dark:bg-slate-900/60">
        {TABS.map((t) => {
          const Icon = t.icon;
          const active = tab === t.key;
          return (
            <button
              key={t.key}
              type="button"
              onClick={() => setTab(t.key)}
              className={`inline-flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium transition ${
                active
                  ? 'bg-brand-600 text-white shadow-sm'
                  : 'text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'
              }`}
            >
              <Icon className="h-4 w-4" /> {t.label}
              {t.key === 'security' && project.security.findings_count > 0 && (
                <span className={`ml-1 rounded-full px-1.5 text-xs ${active ? 'bg-white/20' : 'bg-rose-100 text-rose-700 dark:bg-rose-500/15 dark:text-rose-300'}`}>
                  {project.security.findings_count}
                </span>
              )}
            </button>
          );
        })}
      </div>

      {tab === 'overview' && (
        <OverviewTab
          project={project}
          refreshKey={refreshKey}
          onReload={reload}
          openPlan={openPlan}
          onInitGit={onInitGit}
          onOpenHealth={() => setTab('health')}
        />
      )}
      {tab === 'automation' && (
        <AutomationTab project={project} refreshKey={refreshKey} onReload={reload} openPlan={openPlan} />
      )}
      {tab === 'integration' && <IntegrationTab projectId={project.id} refreshKey={refreshKey} />}
      {tab === 'security' && (
        <SecurityPanel projectId={project.id} onChanged={reload} refreshKey={refreshKey} />
      )}
      {tab === 'health' && (
        <HealthTab
          project={project}
          refreshKey={refreshKey}
          onReload={reload}
          openPlan={openPlan}
          onInitGit={onInitGit}
        />
      )}

      {plan && (
        <PlanPreviewModal
          projectId={project.id}
          plan={plan}
          onClose={() => setPlan(null)}
          onPlanChange={setPlan}
          onApplied={onPlanApplied}
        />
      )}

      <Modal
        open={confirmDelete}
        title="Remove project from RepoPilot?"
        onClose={() => setConfirmDelete(false)}
        footer={
          <>
            <button className="btn-secondary" onClick={() => setConfirmDelete(false)} disabled={busy === 'delete'}>Cancel</button>
            <button className="btn-danger" onClick={removeProject} disabled={busy === 'delete'}>
              {busy === 'delete' ? <Spinner /> : <Trash2 className="h-4 w-4" />} Remove project
            </button>
          </>
        }
      >
        <p className="text-sm text-slate-600 dark:text-slate-300">
          This removes <span className="font-semibold">{project.name}</span> from RepoPilot along with its scan history and activity. Files on disk at{' '}
          <span className="mono">{project.path}</span> are not deleted and the Git repository is not touched.
        </p>
      </Modal>
    </div>
  );
}
