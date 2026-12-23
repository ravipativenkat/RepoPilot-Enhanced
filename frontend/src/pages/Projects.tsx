import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { AlertCircle, FolderOpen, FolderPlus, Plus, RefreshCw, Search, Trash2 } from 'lucide-react';
import { api, ApiError, errorMessage } from '../lib/api';
import { formatDateTime, shortPath } from '../lib/format';
import type { Directory, ProjectDetail, ProjectSummary } from '../lib/types';
import { ErrorBanner, LoadingBlock, Modal, PageHeader, ScoreRing, useToast } from '../components/ui';

interface PickResult {
  picked: boolean;
  available: boolean;
  message: string;
  directory: Directory | null;
}

export default function ProjectsPage() {
  const navigate = useNavigate();
  const toast = useToast();
  const [directories, setDirectories] = useState<Directory[]>([]);
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const [folderPath, setFolderPath] = useState('');
  const [pickerMessage, setPickerMessage] = useState<string | null>(null);

  const [mode, setMode] = useState<'existing' | 'new'>('existing');
  const [rootId, setRootId] = useState<number | ''>('');
  const [subpath, setSubpath] = useState('');
  const [folderName, setFolderName] = useState('');
  const [projectName, setProjectName] = useState('');
  const [description, setDescription] = useState('');

  const [removeRoot, setRemoveRoot] = useState<Directory | null>(null);

  const load = useCallback(async () => {
    try {
      const [dirs, projs] = await Promise.all([
        api.get<{ directories: Directory[] }>('/directories'),
        api.get<{ projects: ProjectSummary[] }>('/projects'),
      ]);
      setDirectories(dirs.directories);
      setProjects(projs.projects);
      setRootId((current) => (current === '' && dirs.directories.length > 0 ? dirs.directories[0].id : current));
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

  const filtered = useMemo(() => {
    const needle = search.trim().toLowerCase();
    if (!needle) return projects;
    return projects.filter(
      (p) =>
        p.name.toLowerCase().includes(needle) ||
        p.path.toLowerCase().includes(needle) ||
        (p.primary_language ?? '').toLowerCase().includes(needle),
    );
  }, [projects, search]);

  async function addFolder(event: React.FormEvent) {
    event.preventDefault();
    if (!folderPath.trim()) return;
    setBusy('add-folder');
    try {
      await api.post<Directory>('/directories', { path: folderPath.trim() });
      setFolderPath('');
      toast('success', 'Workspace folder approved.');
      await load();
    } catch (err) {
      toast('error', errorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  async function browseFolder() {
    setBusy('pick');
    setPickerMessage(null);
    try {
      const result = await api.post<PickResult>('/directories/pick');
      if (result.picked) {
        toast('success', 'Workspace folder added.');
        await load();
      } else {
        setPickerMessage(result.message);
      }
    } catch (err) {
      setPickerMessage(errorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  async function confirmRemoveFolder() {
    if (!removeRoot) return;
    setBusy('remove-root');
    try {
      await api.del(`/directories/${removeRoot.id}`);
      toast('success', 'Folder removed from RepoPilot. Files were not touched.');
      setRemoveRoot(null);
      await load();
    } catch (err) {
      toast('error', errorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  async function registerProject(event: React.FormEvent) {
    event.preventDefault();
    if (rootId === '') return;
    setBusy('register');
    try {
      let created: ProjectDetail;
      if (mode === 'existing') {
        created = await api.post<ProjectDetail>('/projects', {
          root_id: rootId,
          subpath: subpath.trim(),
          name: projectName.trim() || undefined,
          description: description.trim(),
        });
      } else {
        if (!folderName.trim()) {
          toast('error', 'Enter a name for the new folder.');
          return;
        }
        created = await api.post<ProjectDetail>('/projects/new-folder', {
          root_id: rootId,
          folder_name: folderName.trim(),
          name: projectName.trim() || undefined,
          description: description.trim(),
        });
      }
      toast('success', `Registered "${created.name}".`);
      navigate(`/projects/${created.id}`);
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) toast('error', err.message);
      else toast('error', errorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  if (loading) return <LoadingBlock label="Loading projects…" />;

  return (
    <div>
      <PageHeader
        title="My Projects"
        subtitle="Approve workspace folders on this computer, then register the projects inside them."
        actions={
          <button className="btn-secondary" onClick={() => { setLoading(true); load(); }}>
            <RefreshCw className="h-4 w-4" /> Refresh
          </button>
        }
      />
      <ErrorBanner message={error} />

      <div className="grid gap-6 lg:grid-cols-5">
        <section className="card p-5 lg:col-span-2">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
            <FolderOpen className="h-4 w-4 text-brand-500" /> Workspace folders
          </h2>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            RepoPilot can only read or change files inside folders you approve here.
          </p>
          <form onSubmit={addFolder} className="mt-4 space-y-2">
            <label className="label" htmlFor="folder-path">Folder path</label>
            <div className="flex gap-2">
              <input
                id="folder-path"
                className="field"
                placeholder="C:\Users\you\Projects"
                value={folderPath}
                onChange={(e) => setFolderPath(e.target.value)}
                autoComplete="off"
              />
              <button type="submit" className="btn-primary shrink-0" disabled={busy !== null || !folderPath.trim()}>
                <Plus className="h-4 w-4" /> Add
              </button>
            </div>
            <button type="button" className="btn-secondary w-full" onClick={browseFolder} disabled={busy !== null}>
              <FolderOpen className="h-4 w-4" /> {busy === 'pick' ? 'Waiting for folder dialog…' : 'Browse with folder picker'}
            </button>
            {pickerMessage && (
              <p className="flex items-start gap-1.5 rounded-lg bg-slate-100 px-3 py-2 text-xs text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" /> {pickerMessage}
              </p>
            )}
          </form>

          <div className="mt-4 space-y-2">
            {directories.length === 0 ? (
              <p className="rounded-xl border border-dashed border-slate-300 px-3 py-4 text-center text-xs text-slate-500 dark:border-slate-700 dark:text-slate-400">
                No folders approved yet. Add one above to get started.
              </p>
            ) : (
              directories.map((dir) => (
                <div key={dir.id} className="flex items-center gap-2 rounded-xl bg-slate-50 px-3 py-2 dark:bg-slate-950/60">
                  <FolderOpen className="h-4 w-4 shrink-0 text-brand-500" />
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-sm font-medium text-slate-800 dark:text-slate-100" title={dir.path}>
                      {shortPath(dir.path, 38)}
                    </div>
                    <div className="text-[11px] text-slate-400">Approved {formatDateTime(dir.created_at)}</div>
                  </div>
                  <button className="btn-ghost !p-1.5 text-slate-400 hover:text-rose-500" onClick={() => setRemoveRoot(dir)} aria-label={`Remove folder ${dir.path}`}>
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              ))
            )}
          </div>
        </section>

        <section className="card p-5 lg:col-span-3">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
            <FolderPlus className="h-4 w-4 text-brand-500" /> Register a project
          </h2>
          {directories.length === 0 ? (
            <p className="mt-2 text-sm text-slate-500 dark:text-slate-400">Approve a workspace folder first, then come back to register a project.</p>
          ) : (
            <form onSubmit={registerProject} className="mt-4 space-y-4">
              <div className="inline-flex rounded-xl bg-slate-100 p-1 dark:bg-slate-800">
                <button
                  type="button"
                  className={`rounded-lg px-3 py-1.5 text-sm font-medium transition ${mode === 'existing' ? 'bg-white text-slate-900 shadow-sm dark:bg-slate-700 dark:text-white' : 'text-slate-500 dark:text-slate-400'}`}
                  onClick={() => setMode('existing')}
                >
                  Existing folder
                </button>
                <button
                  type="button"
                  className={`rounded-lg px-3 py-1.5 text-sm font-medium transition ${mode === 'new' ? 'bg-white text-slate-900 shadow-sm dark:bg-slate-700 dark:text-white' : 'text-slate-500 dark:text-slate-400'}`}
                  onClick={() => setMode('new')}
                >
                  Create new folder
                </button>
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="label" htmlFor="root-select">Workspace folder</label>
                  <select id="root-select" className="field" value={rootId} onChange={(e) => setRootId(Number(e.target.value))}>
                    {directories.map((dir) => (
                      <option key={dir.id} value={dir.id}>
                        {dir.path}
                      </option>
                    ))}
                  </select>
                </div>
                {mode === 'existing' ? (
                  <div>
                    <label className="label" htmlFor="subpath">Subfolder (optional)</label>
                    <input
                      id="subpath"
                      className="field"
                      placeholder="my-app  (leave empty for the folder itself)"
                      value={subpath}
                      onChange={(e) => setSubpath(e.target.value)}
                      autoComplete="off"
                    />
                  </div>
                ) : (
                  <div>
                    <label className="label" htmlFor="folder-name">New folder name</label>
                    <input
                      id="folder-name"
                      className="field"
                      placeholder="my-new-app"
                      value={folderName}
                      onChange={(e) => setFolderName(e.target.value)}
                      autoComplete="off"
                    />
                  </div>
                )}
                <div>
                  <label className="label" htmlFor="project-name">Display name (optional)</label>
                  <input id="project-name" className="field" placeholder="Uses the folder name" value={projectName} onChange={(e) => setProjectName(e.target.value)} autoComplete="off" />
                </div>
                <div>
                  <label className="label" htmlFor="project-desc">Description (optional)</label>
                  <input id="project-desc" className="field" placeholder="Short summary for the README" value={description} onChange={(e) => setDescription(e.target.value)} autoComplete="off" />
                </div>
              </div>
              <button type="submit" className="btn-primary" disabled={busy !== null}>
                {busy === 'register' ? 'Detecting project…' : mode === 'existing' ? 'Register and detect' : 'Create folder and detect'}
              </button>
            </form>
          )}
        </section>
      </div>

      <div className="mt-8">
        <div className="mb-3 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
            Registered projects <span className="ml-1 rounded-full bg-slate-200 px-2 py-0.5 text-xs text-slate-600 dark:bg-slate-800 dark:text-slate-300">{projects.length}</span>
          </h2>
          {projects.length > 0 && (
            <div className="relative w-full sm:w-64">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <input className="field !pl-9" placeholder="Search projects…" value={search} onChange={(e) => setSearch(e.target.value)} aria-label="Search projects" />
            </div>
          )}
        </div>

        {filtered.length === 0 ? (
          <p className="rounded-2xl border border-dashed border-slate-300 px-4 py-8 text-center text-sm text-slate-500 dark:border-slate-700 dark:text-slate-400">
            {projects.length === 0 ? 'No projects registered yet. Use the form above to add your first project.' : 'No projects match your search.'}
          </p>
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {filtered.map((project) => (
              <Link key={project.id} to={`/projects/${project.id}`} className="card group block p-4 transition hover:border-brand-300 hover:shadow-md dark:hover:border-brand-500/40">
                <div className="flex items-start gap-4">
                  <ScoreRing score={project.readiness_score} size={54} stroke={6} />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <h3 className="truncate text-[15px] font-semibold text-slate-900 group-hover:text-brand-600 dark:text-white dark:group-hover:text-brand-300">{project.name}</h3>
                    </div>
                    <p className="mt-0.5 truncate text-xs text-slate-500 dark:text-slate-400" title={project.path}>{project.path}</p>
                    <div className="mt-2 flex flex-wrap items-center gap-1.5">
                      {project.primary_language && <span className="chip bg-brand-50 text-brand-700 dark:bg-brand-500/15 dark:text-brand-200">{project.primary_language}</span>}
                      {project.frameworks.slice(0, 3).map((fw) => (
                        <span key={fw} className="chip bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300">{fw}</span>
                      ))}
                      {project.frameworks.length > 3 && <span className="chip bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400">+{project.frameworks.length - 3}</span>}
                    </div>
                  </div>
                </div>
                <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-slate-100 pt-3 text-xs text-slate-500 dark:border-slate-800 dark:text-slate-400">
                  <span className="inline-flex items-center gap-1.5">
                    <span className={`h-1.5 w-1.5 rounded-full ${project.is_git_repo ? 'bg-emerald-500' : 'bg-slate-300 dark:bg-slate-600'}`} />
                    {project.is_git_repo ? `Git · ${project.default_branch}` : 'No Git yet'}
                  </span>
                  {project.github_full_name && <span className="truncate">GitHub · {project.github_full_name}</span>}
                  {project.needs_attention && <span className="font-medium text-amber-600 dark:text-amber-400">{project.attention_reasons.length} item(s) to review</span>}
                </div>
              </Link>
            ))}
          </div>
        )}
      </div>

      <Modal
        open={removeRoot !== null}
        title="Remove workspace folder?"
        onClose={() => setRemoveRoot(null)}
        footer={
          <>
            <button className="btn-secondary" onClick={() => setRemoveRoot(null)}>Cancel</button>
            <button className="btn-danger" onClick={confirmRemoveFolder} disabled={busy !== null}>Remove folder</button>
          </>
        }
      >
        <p className="text-sm text-slate-600 dark:text-slate-300">
          <span className="mono break-all">{removeRoot?.path}</span> will no longer be accessible from RepoPilot. No files on disk are deleted.
          Remove its projects first if any are registered inside it.
        </p>
      </Modal>
    </div>
  );
}
