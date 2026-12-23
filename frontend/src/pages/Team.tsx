import { useCallback, useEffect, useState } from 'react';
import { AtSign, Mail, Plus, ShieldCheck, Trash2, Users, UserRoundPlus } from 'lucide-react';
import { api, errorMessage } from '../lib/api';
import type { ProjectSummary } from '../lib/types';
import { Chip, EmptyState, ErrorBanner, LoadingBlock, PageHeader, Spinner, useToast } from '../components/ui';

type Role = 'owner' | 'maintainer' | 'developer' | 'reviewer' | 'viewer';
type Member = { id: number; display_name: string; github_username: string | null; email: string | null; role: Role; created_at: string };
const ROLES: Role[] = ['owner', 'maintainer', 'developer', 'reviewer', 'viewer'];

export default function TeamPage() {
  const toast = useToast();
  const [members, setMembers] = useState<Member[]>([]);
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [name, setName] = useState('');
  const [githubUsername, setGithubUsername] = useState('');
  const [email, setEmail] = useState('');
  const [role, setRole] = useState<Role>('developer');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const [team, projectData] = await Promise.all([
        api.get<{ members: Member[] }>('/team/members'),
        api.get<{ projects: ProjectSummary[] }>('/projects'),
      ]);
      setMembers(team.members);
      setProjects(projectData.projects);
      setError(null);
    } catch (err) { setError(errorMessage(err)); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => { refresh(); }, [refresh]);

  async function addMember(event: React.FormEvent) {
    event.preventDefault();
    if (!name.trim()) return;
    setBusy(true);
    try {
      await api.post('/team/members', { display_name: name.trim(), github_username: githubUsername.trim() || null, email: email.trim() || null, role });
      setName(''); setGithubUsername(''); setEmail(''); setRole('developer');
      toast('success', 'Contributor added to the local roster.');
      await refresh();
    } catch (err) { toast('error', errorMessage(err)); }
    finally { setBusy(false); }
  }

  async function updateRole(member: Member, nextRole: Role) {
    try {
      const updated = await api.patch<Member>(`/team/members/${member.id}`, { role: nextRole });
      setMembers((items) => items.map((item) => item.id === updated.id ? updated : item));
      toast('success', `${updated.display_name} is now a ${nextRole}.`);
    } catch (err) { toast('error', errorMessage(err)); }
  }

  async function removeMember(member: Member) {
    if (!window.confirm(`Remove ${member.display_name} from the local roster? Their tasks will become unassigned.`)) return;
    try {
      await api.del(`/team/members/${member.id}`);
      setMembers((items) => items.filter((item) => item.id !== member.id));
      toast('success', 'Contributor removed.');
    } catch (err) { toast('error', errorMessage(err)); }
  }

  if (loading) return <LoadingBlock label="Loading team workspace…" />;

  return (
    <div className="space-y-6">
      <PageHeader title="Team workspace" subtitle="Keep contributors, ownership and review responsibilities organized alongside your repository work." />
      <ErrorBanner message={error} />
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.35fr)_minmax(300px,0.8fr)]">
        <section className="card p-5">
          <div className="mb-4 flex items-center justify-between gap-3"><div><h2 className="section-title">Contributor roster</h2><p className="section-copy">Use GitHub usernames to make branch and task ownership easy to recognize.</p></div><Chip>{members.length} members</Chip></div>
          {members.length === 0 ? <EmptyState icon={<Users className="h-6 w-6" />} title="No contributors added yet"><p>Add the people contributing to these repositories. You can assign them to work in the Kanban board.</p></EmptyState> : (
            <div className="divide-y divide-slate-100 dark:divide-slate-800">
              {members.map((member) => <article key={member.id} className="flex flex-col gap-3 py-4 first:pt-0 sm:flex-row sm:items-center">
                <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-brand-50 text-sm font-bold text-brand-700 dark:bg-brand-500/15 dark:text-brand-200">{member.display_name.split(/\s+/).map((part) => part[0]).slice(0, 2).join('').toUpperCase()}</div>
                <div className="min-w-0 flex-1"><div className="truncate text-sm font-semibold text-slate-900 dark:text-white">{member.display_name}</div><div className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-xs text-slate-500 dark:text-slate-400">{member.github_username && <span className="inline-flex items-center gap-1"><AtSign className="h-3 w-3" />{member.github_username}</span>}{member.email && <span className="inline-flex items-center gap-1"><Mail className="h-3 w-3" />{member.email}</span>}</div></div>
                <label className="sr-only" htmlFor={`role-${member.id}`}>Role for {member.display_name}</label><select id={`role-${member.id}`} className="field min-w-36 sm:w-40" value={member.role} onChange={(event) => updateRole(member, event.target.value as Role)}>{ROLES.map((item) => <option key={item} value={item}>{item[0].toUpperCase() + item.slice(1)}</option>)}</select>
                <button className="btn-ghost self-end !p-2 text-rose-600 hover:bg-rose-50 dark:text-rose-300 dark:hover:bg-rose-500/10 sm:self-auto" onClick={() => removeMember(member)} aria-label={`Remove ${member.display_name}`}><Trash2 className="h-4 w-4" /></button>
              </article>)}
            </div>
          )}
        </section>

        <div className="space-y-5">
          <section className="card p-5">
            <div className="mb-4 flex items-center gap-2"><UserRoundPlus className="h-4 w-4 text-brand-500" /><div><h2 className="section-title">Add a contributor</h2><p className="section-copy">Roster records stay in RepoPilot’s local database.</p></div></div>
            <form onSubmit={addMember} className="space-y-3">
              <div><label className="label" htmlFor="member-name">Full name</label><input id="member-name" className="field" required maxLength={120} value={name} onChange={(event) => setName(event.target.value)} placeholder="Alex Morgan" /></div>
              <div><label className="label" htmlFor="member-gh">GitHub username</label><input id="member-gh" className="field" maxLength={39} value={githubUsername} onChange={(event) => setGithubUsername(event.target.value)} placeholder="alexm" /></div>
              <div><label className="label" htmlFor="member-email">Email (optional)</label><input id="member-email" type="email" className="field" value={email} onChange={(event) => setEmail(event.target.value)} placeholder="alex@example.com" /></div>
              <div><label className="label" htmlFor="member-role">Default role</label><select id="member-role" className="field" value={role} onChange={(event) => setRole(event.target.value as Role)}>{ROLES.map((item) => <option key={item} value={item}>{item[0].toUpperCase() + item.slice(1)}</option>)}</select></div>
              <button className="btn-primary w-full" disabled={!name.trim() || busy}>{busy ? <Spinner /> : <Plus className="h-4 w-4" />} Add to roster</button>
            </form>
          </section>
          <section className="card p-5">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white"><ShieldCheck className="h-4 w-4 text-brand-500" /> Workspace boundary</h2>
            <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">This is a local contributor directory for planning, assignment and attribution. It does not create accounts or grant access to project files. GitHub repository permissions remain managed by GitHub.</p>
            <div className="mt-4 flex flex-wrap gap-2"><Chip>{projects.length} registered projects</Chip><Chip tone="brand">Roles: owner · maintainer · developer · reviewer · viewer</Chip></div>
          </section>
        </div>
      </div>
    </div>
  );
}
