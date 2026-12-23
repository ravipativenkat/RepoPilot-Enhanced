export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '—';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString(undefined, { day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' });
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

export function shortSha(sha: string | null | undefined): string {
  return sha ? sha.slice(0, 7) : '';
}

export function shortPath(path: string, max = 44): string {
  if (path.length <= max) return path;
  return `…${path.slice(path.length - max + 1)}`;
}

export function scoreTone(score: number | null | undefined): string {
  if (score === null || score === undefined) return 'text-slate-400';
  if (score >= 90) return 'text-emerald-500';
  if (score >= 75) return 'text-brand-500';
  if (score >= 60) return 'text-amber-500';
  return 'text-rose-500';
}

export function scoreStroke(score: number | null | undefined): string {
  if (score === null || score === undefined) return '#94a3b8';
  if (score >= 90) return '#10b981';
  if (score >= 75) return '#3b6cf6';
  if (score >= 60) return '#f59e0b';
  return '#f43f5e';
}

export const MODE_LABELS: Record<string, { label: string; description: string }> = {
  manual: {
    label: 'Manual',
    description: 'Every change — applying files, committing, pushing — asks for an explicit confirmation first.',
  },
  semi_automatic: {
    label: 'Semi-automatic',
    description: 'Recommended. RepoPilot previews changes and applies them when you click; publishing always asks for approval.',
  },
  automatic: {
    label: 'Automatic',
    description: 'Routine actions run as soon as you trigger them. Security blocks and publishing approval still apply.',
  },
};

export const SEVERITY_STYLES: Record<string, string> = {
  critical: 'bg-rose-100 text-rose-700 dark:bg-rose-500/15 dark:text-rose-300',
  high: 'bg-orange-100 text-orange-700 dark:bg-orange-500/15 dark:text-orange-300',
  medium: 'bg-amber-100 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300',
  low: 'bg-sky-100 text-sky-700 dark:bg-sky-500/15 dark:text-sky-300',
  info: 'bg-sky-100 text-sky-700 dark:bg-sky-500/15 dark:text-sky-300',
  warning: 'bg-amber-100 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300',
};

export const ACTION_LABELS: Record<string, string> = {
  'project.register': 'Registered project',
  'project.create_folder': 'Created project folder',
  'project.update': 'Updated project',
  'project.rescan': 'Re-scanned project',
  'project.remove': 'Removed project',
  'directory.add': 'Added workspace folder',
  'directory.remove': 'Removed workspace folder',
  'automation.preview': 'Prepared preview',
  'automation.apply': 'Applied files',
  'git.init': 'Initialized Git',
  'git.configure_user': 'Set Git author',
  'git.commit': 'Commit',
  'git.push': 'Push',
  'github.publish': 'Published to GitHub',
  'security.scan': 'Security scan',
  'settings.update': 'Updated settings',
  'system.backup': 'Created backup',
};
