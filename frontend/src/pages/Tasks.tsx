import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { CalendarDays, CirclePlus, ExternalLink, GitBranch, ListChecks, Plus, Trash2 } from 'lucide-react';
import { api, errorMessage } from '../lib/api';
import type { ProjectSummary } from '../lib/types';
import { Chip, EmptyState, ErrorBanner, LoadingBlock, PageHeader, Spinner, useToast } from '../components/ui';

type TaskStatus = 'backlog' | 'todo' | 'in_progress' | 'review' | 'done';
type TaskPriority = 'low' | 'medium' | 'high' | 'urgent';
type Task = { id: number; title: string; description: string; status: TaskStatus; priority: TaskPriority; project_id: number | null; project_name: string | null; assignee_id: number | null; assignee_name: string | null; branch_name: string | null; pull_request_url: string | null; commit_sha: string | null; due_date: string | null; updated_at: string };
type Member = { id: number; display_name: string };
const COLUMNS: { key: TaskStatus; label: string; tone: string }[] = [
  { key: 'backlog', label: 'Backlog', tone: 'slate' },
  { key: 'todo', label: 'To do', tone: 'brand' },
  { key: 'in_progress', label: 'In progress', tone: 'amber' },
  { key: 'review', label: 'Review', tone: 'violet' },
  { key: 'done', label: 'Done', tone: 'emerald' },
];
const PRIORITY_STYLE: Record<TaskPriority, string> = {
  low: 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300',
  medium: 'bg-sky-100 text-sky-700 dark:bg-sky-500/15 dark:text-sky-300',
  high: 'bg-amber-100 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300',
  urgent: 'bg-rose-100 text-rose-700 dark:bg-rose-500/15 dark:text-rose-300',
};

export default function TasksPage() {
  const toast = useToast();
  const [tasks, setTasks] = useState<Task[]>([]);
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [members, setMembers] = useState<Member[]>([]);
  const [filterProject, setFilterProject] = useState<number | ''>('');
  const [search, setSearch] = useState('');
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [projectId, setProjectId] = useState<number | ''>('');
  const [assigneeId, setAssigneeId] = useState<number | ''>('');
  const [priority, setPriority] = useState<TaskPriority>('medium');
  const [dueDate, setDueDate] = useState('');
  const [branchName, setBranchName] = useState('');
  const [pullRequestUrl, setPullRequestUrl] = useState('');
  const [commitSha, setCommitSha] = useState('');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const [taskData, projectData, memberData] = await Promise.all([
        api.get<{ tasks: Task[] }>(`/tasks${filterProject ? `?project_id=${filterProject}` : ''}`),
        api.get<{ projects: ProjectSummary[] }>('/projects'),
        api.get<{ members: Member[] }>('/team/members'),
      ]);
      setTasks(taskData.tasks);
      setProjects(projectData.projects);
      setMembers(memberData.members);
      setError(null);
    } catch (err) { setError(errorMessage(err)); }
    finally { setLoading(false); }
  }, [filterProject]);

  useEffect(() => { refresh(); }, [refresh]);

  async function createTask(event: FormEvent) {
    event.preventDefault();
    if (!title.trim()) return;
    setBusy(true);
    try {
      await api.post('/tasks', { title: title.trim(), description: description.trim(), priority, project_id: projectId || null, assignee_id: assigneeId || null, due_date: dueDate || null, branch_name: branchName.trim() || null, pull_request_url: pullRequestUrl.trim() || null, commit_sha: commitSha.trim() || null });
      setTitle(''); setDescription(''); setDueDate(''); setAssigneeId(''); setPriority('medium'); setBranchName(''); setPullRequestUrl(''); setCommitSha('');
      toast('success', 'Task added to the board.');
      await refresh();
    } catch (err) { toast('error', errorMessage(err)); }
    finally { setBusy(false); }
  }

  async function moveTask(task: Task, status: TaskStatus) {
    try {
      const updated = await api.patch<Task>(`/tasks/${task.id}`, { status });
      setTasks((items) => items.map((item) => item.id === updated.id ? updated : item));
    } catch (err) { toast('error', errorMessage(err)); }
  }

  async function removeTask(task: Task) {
    if (!window.confirm(`Delete “${task.title}”?`)) return;
    try { await api.del(`/tasks/${task.id}`); setTasks((items) => items.filter((item) => item.id !== task.id)); toast('success', 'Task deleted.'); }
    catch (err) { toast('error', errorMessage(err)); }
  }

  if (loading) return <LoadingBlock label="Loading task board…" />;
  const filteredTasks = tasks.filter((task) => `${task.title} ${task.description} ${task.project_name ?? ''} ${task.assignee_name ?? ''}`.toLowerCase().includes(search.trim().toLowerCase()));

  return (
    <div className="space-y-6">
      <PageHeader title="Tasks & Kanban" subtitle="Track the work from backlog through review, linked to projects, branches and contributors." actions={<Chip tone="brand">{filteredTasks.filter((task) => task.status !== 'done').length} open tasks</Chip>} />
      <ErrorBanner message={error} />
      <section className="card p-5">
        <div className="mb-4 flex items-center gap-2"><CirclePlus className="h-4 w-4 text-brand-500" /><div><h2 className="section-title">Add work item</h2><p className="section-copy">Optional project, assignee and due date keep the board connected to actual work.</p></div></div>
        <form onSubmit={createTask} className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          <div><label className="label" htmlFor="task-title">Task title</label><input id="task-title" className="field" required maxLength={180} value={title} onChange={(event) => setTitle(event.target.value)} placeholder="Review the authentication flow" /></div>
          <div><label className="label" htmlFor="task-description">Description</label><input id="task-description" className="field" maxLength={5000} value={description} onChange={(event) => setDescription(event.target.value)} placeholder="Acceptance criteria or notes" /></div>
          <div><label className="label" htmlFor="task-project">Project</label><select id="task-project" className="field" value={projectId} onChange={(event) => setProjectId(event.target.value ? Number(event.target.value) : '')}><option value="">No project</option>{projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}</select></div>
          <div><label className="label" htmlFor="task-assignee">Assignee</label><select id="task-assignee" className="field" value={assigneeId} onChange={(event) => setAssigneeId(event.target.value ? Number(event.target.value) : '')}><option value="">Unassigned</option>{members.map((member) => <option key={member.id} value={member.id}>{member.display_name}</option>)}</select></div>
          <div><label className="label" htmlFor="task-priority">Priority</label><select id="task-priority" className="field" value={priority} onChange={(event) => setPriority(event.target.value as TaskPriority)}><option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option><option value="urgent">Urgent</option></select></div>
          <div><label className="label" htmlFor="task-due">Due</label><input id="task-due" type="date" className="field" value={dueDate} onChange={(event) => setDueDate(event.target.value)} /></div>
          <div><label className="label" htmlFor="task-branch">Branch</label><input id="task-branch" className="field" value={branchName} onChange={(event) => setBranchName(event.target.value)} placeholder="feature/auth" /></div>
          <div><label className="label" htmlFor="task-pr-url">Pull request URL</label><input id="task-pr-url" type="url" className="field" value={pullRequestUrl} onChange={(event) => setPullRequestUrl(event.target.value)} placeholder="https://github.com/…" /></div>
          <div><label className="label" htmlFor="task-commit">Commit SHA</label><input id="task-commit" className="field mono" maxLength={40} value={commitSha} onChange={(event) => setCommitSha(event.target.value)} placeholder="optional" /></div>
          <div className="flex items-end"><button className="btn-primary w-full" disabled={!title.trim() || busy}>{busy ? <Spinner /> : <Plus className="h-4 w-4" />} Add task</button></div>
        </form>
      </section>

      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div><label className="label" htmlFor="task-filter-project">Project filter</label><select id="task-filter-project" className="field min-w-52" value={filterProject} onChange={(event) => setFilterProject(event.target.value ? Number(event.target.value) : '')}><option value="">All projects</option>{projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}</select></div>
        <div className="w-full sm:max-w-xs"><label className="label" htmlFor="task-search">Search tasks</label><input id="task-search" className="field" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Title, project or contributor" /></div>
      </div>

      <div className="kanban-scroll -mx-4 overflow-x-auto px-4 pb-2 sm:-mx-6 sm:px-6 lg:-mx-8 lg:px-8">
        <div className="grid min-w-[1120px] grid-cols-5 gap-4">
          {COLUMNS.map((column) => {
            const columnTasks = filteredTasks.filter((task) => task.status === column.key);
            return <section key={column.key} onDragOver={(event) => event.preventDefault()} onDrop={(event) => { event.preventDefault(); const id = Number(event.dataTransfer.getData('text/task-id')); const task = tasks.find((item) => item.id === id); if (task && task.status !== column.key) moveTask(task, column.key); }} className="kanban-column rounded-2xl border border-slate-200/80 bg-slate-100/60 p-3 dark:border-slate-800 dark:bg-slate-950/50">
              <div className="mb-3 flex items-center justify-between px-1"><h2 className="text-sm font-semibold text-slate-800 dark:text-slate-100">{column.label}</h2><span className="count-pill">{columnTasks.length}</span></div>
              <div className="space-y-3">
                {columnTasks.map((task) => <article key={task.id} draggable onDragStart={(event) => { event.dataTransfer.setData('text/task-id', String(task.id)); event.dataTransfer.effectAllowed = 'move'; }} className="task-card cursor-grab rounded-xl border border-slate-200 bg-white p-3.5 shadow-sm transition hover:-translate-y-0.5 hover:shadow-md active:cursor-grabbing dark:border-slate-800 dark:bg-slate-900">
                  <div className="flex items-start gap-2"><h3 className="min-w-0 flex-1 text-sm font-semibold leading-5 text-slate-900 dark:text-white">{task.title}</h3><button className="btn-ghost !p-1 text-slate-400 hover:text-rose-600" onClick={() => removeTask(task)} aria-label={`Delete ${task.title}`}><Trash2 className="h-3.5 w-3.5" /></button></div>
                  {task.description && <p className="mt-2 line-clamp-3 text-xs leading-5 text-slate-500 dark:text-slate-400">{task.description}</p>}
                  <div className="mt-3 flex flex-wrap items-center gap-1.5"><span className={`chip capitalize ${PRIORITY_STYLE[task.priority]}`}>{task.priority}</span>{task.project_name && <Chip tone="brand">{task.project_name}</Chip>}</div>
                  {task.assignee_name && <div className="mt-3 flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300"><span className="avatar-small">{task.assignee_name.slice(0, 1).toUpperCase()}</span>{task.assignee_name}</div>}
                  {task.branch_name && <div className="mono mt-2 flex items-center gap-1 truncate text-[11px] text-slate-500"><GitBranch className="h-3 w-3" />{task.branch_name}</div>}
                  {task.commit_sha && <div className="mono mt-2 truncate text-[11px] text-slate-500" title={task.commit_sha}>Commit {task.commit_sha.slice(0, 10)}</div>}
                  {task.due_date && <div className="mt-2 flex items-center gap-1 text-[11px] text-slate-500"><CalendarDays className="h-3 w-3" />Due {new Date(`${task.due_date}T00:00:00`).toLocaleDateString()}</div>}
                  {task.pull_request_url && <a href={task.pull_request_url} target="_blank" rel="noreferrer" className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-brand-600 dark:text-brand-300">Linked pull request <ExternalLink className="h-3 w-3" /></a>}
                  <label className="label mt-3" htmlFor={`task-status-${task.id}`}>Move to</label><select id={`task-status-${task.id}`} className="field !py-1.5 text-xs" value={task.status} onChange={(event) => moveTask(task, event.target.value as TaskStatus)}>{COLUMNS.map((item) => <option key={item.key} value={item.key}>{item.label}</option>)}</select>
                </article>)}
                {columnTasks.length === 0 && <div className="rounded-xl border border-dashed border-slate-300 px-3 py-7 text-center text-xs text-slate-400 dark:border-slate-700">No tasks here</div>}
              </div>
            </section>;
          })}
        </div>
      </div>
      {filteredTasks.length === 0 && <EmptyState icon={<ListChecks className="h-6 w-6" />} title={tasks.length ? 'No matching tasks' : 'Your board is ready'}><p>{tasks.length ? 'Try clearing the search or project filter.' : 'Create your first task above to start planning the work.'}</p></EmptyState>}
    </div>
  );
}
