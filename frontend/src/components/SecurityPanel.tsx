import { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  ChevronDown,
  ChevronRight,
  EyeOff,
  FileWarning,
  History,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  ShieldQuestion,
} from 'lucide-react';
import { api, errorMessage } from '../lib/api';
import { formatDateTime, SEVERITY_STYLES } from '../lib/format';
import type { Finding, Plan, SecurityAudit, SecurityOverview, SecurityScan } from '../lib/types';
import PlanPreviewModal, { type ApplyResult } from './PlanPreviewModal';
import { ErrorBanner, LoadingBlock, SecurityStatusBadge, SeverityBadge, Spinner, useToast } from './ui';

const SCOPES: { value: 'files' | 'staged' | 'history'; label: string; hint: string }[] = [
  { value: 'files', label: 'Scan project files', hint: 'Walks the project (skipping node_modules, .venv and friends) for secrets and sensitive files.' },
  { value: 'history', label: 'Scan commit history', hint: 'Checks committed patches for secrets that may still live in Git history.' },
  { value: 'staged', label: 'Scan staged changes', hint: 'Checks only what is currently staged for the next commit.' },
];

export function FindingCard({ finding, defaultOpen = false }: { finding: Finding; defaultOpen?: boolean }) {
  const [open, setOpen] = useState(defaultOpen);
  const guidance = finding.guidance;
  return (
    <div className="rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900/60">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-start gap-3 p-3 text-left"
        aria-expanded={open}
      >
        <span className="mt-0.5 text-slate-400">{open ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}</span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <SeverityBadge severity={finding.severity} />
            <span className="mono text-xs font-semibold text-slate-700 dark:text-slate-200">{finding.rule_id}</span>
            <span className="text-xs text-slate-400 dark:text-slate-500">{finding.category}</span>
          </div>
          <p className="mt-1 break-all text-sm text-slate-800 dark:text-slate-100">
            <span className="mono">{finding.file_path}</span>
            {finding.line ? <span className="text-slate-500">:{finding.line}</span> : null}
            {finding.commit_sha && <span className="ml-2 text-xs text-slate-500">commit {finding.commit_sha.slice(0, 7)}</span>}
          </p>
          <p className="mono mt-1 truncate rounded bg-slate-100 px-2 py-1 text-xs text-slate-600 dark:bg-slate-800 dark:text-slate-300" title={finding.masked_excerpt}>
            {finding.masked_excerpt}
          </p>
        </div>
      </button>
      {open && guidance && (
        <div className="space-y-3 border-t border-slate-100 px-4 py-3 text-sm dark:border-slate-800">
          <p className="text-slate-700 dark:text-slate-300">{guidance.explanation}</p>
          <div>
            <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">Safe remediation</p>
            <ol className="list-decimal space-y-1 pl-5 text-slate-700 dark:text-slate-300">
              {guidance.rotate_steps.map((step, i) => (
                <li key={i}>{step}</li>
              ))}
            </ol>
          </div>
          {guidance.env_hint && (
            <p className="rounded-lg bg-slate-100 px-3 py-2 text-xs text-slate-700 dark:bg-slate-800 dark:text-slate-300">
              <span className="font-semibold">Instead:</span> {guidance.env_hint}
            </p>
          )}
          <p className="flex items-center gap-1.5 text-xs text-slate-500 dark:text-slate-400">
            <EyeOff className="h-3.5 w-3.5" /> RepoPilot never displays the full secret. Rotate the credential first, then remove it from the file.
          </p>
        </div>
      )}
    </div>
  );
}

export interface BlockedState {
  action: 'commit' | 'push';
  message: string;
  findings: Finding[];
  scan_id: number | null;
}

export default function SecurityPanel({
  projectId,
  onChanged,
  refreshKey = 0,
}: {
  projectId: number;
  onChanged?: () => void;
  refreshKey?: number;
}) {
  const toast = useToast();
  const [overview, setOverview] = useState<SecurityOverview | null>(null);
  const [scans, setScans] = useState<SecurityScan[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [scanning, setScanning] = useState<string | null>(null);
  const [showHistory, setShowHistory] = useState(false);
  const [auditReport, setAuditReport] = useState<SecurityAudit | null>(null);
  const [auditing, setAuditing] = useState(false);
  const [ignorePlan, setIgnorePlan] = useState<Plan | null>(null);
  const [preparingIgnore, setPreparingIgnore] = useState(false);

  const load = useCallback(async () => {
    try {
      const [ov, sc] = await Promise.all([
        api.get<SecurityOverview>(`/projects/${projectId}/security/overview`),
        api.get<{ scans: SecurityScan[] }>(`/projects/${projectId}/security/scans`),
      ]);
      setOverview(ov);
      setScans(sc.scans);
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    load();
  }, [load, refreshKey]);

  async function runScan(scope: 'files' | 'staged' | 'history') {
    setScanning(scope);
    setError(null);
    try {
      const scan = await api.post<SecurityScan>(`/projects/${projectId}/security/scan`, {
        scope,
        use_gitleaks: true,
      });
      toast(
        scan.findings_count > 0 ? 'error' : 'success',
        scan.findings_count > 0
          ? `Scan finished: ${scan.findings_count} finding(s) need review.`
          : `Scan finished: no secrets found in ${scan.files_scanned} file(s).`,
      );
      await load();
      onChanged?.();
    } catch (err) {
      toast('error', errorMessage(err));
    } finally {
      setScanning(null);
    }
  }

  async function runAudit() {
    setAuditing(true);
    setError(null);
    try {
      const report = await api.post<SecurityAudit>(`/projects/${projectId}/security/audit`);
      setAuditReport(report);
      toast(report.counts.finding > 0 ? 'error' : 'success', `Security review finished: ${report.counts.finding} finding(s), ${report.counts.manual_review} manual check(s).`);
      await load();
      onChanged?.();
    } catch (err) {
      toast('error', errorMessage(err));
    } finally {
      setAuditing(false);
    }
  }

  async function previewSafeGitignore() {
    setPreparingIgnore(true);
    setError(null);
    try {
      const plan = await api.post<Plan>(`/projects/${projectId}/plans`, { kind: 'gitignore', options: {} });
      setIgnorePlan(plan);
    } catch (err) {
      toast('error', errorMessage(err));
    } finally {
      setPreparingIgnore(false);
    }
  }

  function handleSafeGitignoreApplied(results: ApplyResult[]) {
    setIgnorePlan(null);
    const changed = results.some((result) => result.result === 'created' || result.result === 'overwritten');
    toast('success', changed
      ? 'Git ignore protections applied. Local files were kept; RepoPilot is rescanning.'
      : 'No .gitignore changes were needed. RepoPilot is rescanning.');
    void runScan('files');
  }

  if (loading) return <LoadingBlock label="Loading security overview…" />;

  const summary = overview?.summary;
  const findings = overview?.latest_scan?.findings ?? [];
  const counts = summary?.severity_counts ?? { critical: 0, high: 0, medium: 0, low: 0 };
  const watch = overview?.watchlist;

  const statusIcon =
    summary?.status === 'clean' ? (
      <ShieldCheck className="h-5 w-5 text-emerald-500" />
    ) : summary?.status === 'not_scanned' ? (
      <ShieldQuestion className="h-5 w-5 text-slate-400" />
    ) : (
      <ShieldAlert className="h-5 w-5 text-rose-500" />
    );

  return (
    <div className="space-y-5">
      <ErrorBanner message={error} onDismiss={() => setError(null)} />

      <div className="card p-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-start gap-3">
            <div className="mt-0.5">{statusIcon}</div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="text-base font-semibold text-slate-900 dark:text-white">Security Guardian</h3>
                {summary && <SecurityStatusBadge status={summary.status} />}
              </div>
              <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
                {summary?.status === 'not_scanned'
                  ? 'This project has not been scanned yet. Run a scan to check for secrets and sensitive files.'
                  : summary?.status === 'clean'
                    ? 'The latest scan found no secrets. Commits and pushes are allowed.'
                    : 'The latest scan found items that need attention. Commits and pushes are blocked unless you bypass with a reason.'}
              </p>
              {summary?.last_scan_at && (
                <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                  Last scan {formatDateTime(summary.last_scan_at)} · scope: {summary.scope ?? '—'}
                </p>
              )}
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            {SCOPES.map((s) => (
              <button
                key={s.value}
                className={s.value === 'files' ? 'btn-primary' : 'btn-secondary'}
                onClick={() => runScan(s.value)}
                disabled={scanning !== null}
                title={s.hint}
              >
                {scanning === s.value ? <Spinner /> : <RotateCcw className="h-4 w-4" />}
                {s.label}
              </button>
            ))}
            <button className="btn-secondary" onClick={runAudit} disabled={scanning !== null || auditing}>
              {auditing ? <Spinner /> : <ShieldCheck className="h-4 w-4" />}
              Full security audit
            </button>
          </div>
        </div>

        <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
          {(['critical', 'high', 'medium', 'low'] as const).map((sev) => (
            <div key={sev} className="rounded-xl border border-slate-200 px-3 py-2 dark:border-slate-800">
              <p className="text-xs uppercase tracking-wide text-slate-500 dark:text-slate-400">{sev}</p>
              <p className={`mt-0.5 text-xl font-bold ${counts[sev] > 0 ? SEVERITY_STYLES[sev].split(' ')[1] : 'text-slate-400'}`}>
                {counts[sev]}
              </p>
            </div>
          ))}
        </div>

        {overview?.gitleaks && (
          <p className="mt-3 text-xs text-slate-500 dark:text-slate-400">
            {overview.gitleaks.installed
              ? 'Optional Gitleaks CLI detected and included in scans.'
              : 'Built-in scanner active. Install the optional Gitleaks CLI to add a second opinion.'}
          </p>
        )}
      </div>

      {auditReport && (
        <section className="card p-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h3 className="text-base font-semibold text-slate-900 dark:text-white">Security audit</h3>
              <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
                Reviewed {auditReport.files_reviewed} source files. This audit reports concrete patterns and separates controls that need human review.
              </p>
            </div>
            <span className={`chip ${auditReport.status === 'action_required' ? 'bg-rose-100 text-rose-700 dark:bg-rose-500/15 dark:text-rose-300' : auditReport.status === 'review_required' ? 'bg-amber-100 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300' : 'bg-emerald-100 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300'}`}>
              {auditReport.status.replace(/_/g, ' ')}
            </span>
          </div>
          <div className="mt-3 grid grid-cols-3 gap-2">
            <AuditCount label="Findings" value={auditReport.counts.finding} tone="rose" />
            <AuditCount label="Manual review" value={auditReport.counts.manual_review} tone="amber" />
            <AuditCount label="Passed" value={auditReport.counts.passed} tone="emerald" />
          </div>
          <div className="mt-4 space-y-2">
            {auditReport.checks.map((check) => (
              <details key={check.id} className="rounded-xl border border-slate-200 p-3 dark:border-slate-800">
                <summary className="cursor-pointer list-none">
                  <span className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-medium text-slate-800 dark:text-slate-100">{check.title}</span>
                    <span className={`chip capitalize ${check.status === 'finding' ? 'bg-rose-100 text-rose-700 dark:bg-rose-500/15 dark:text-rose-300' : check.status === 'manual_review' ? 'bg-amber-100 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300' : 'bg-emerald-100 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300'}`}>{check.status.replace(/_/g, ' ')}</span>
                  </span>
                </summary>
                <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">{check.summary}</p>
                {check.findings.length > 0 && (
                  <div className="mt-3 space-y-2">
                    {check.findings.map((finding, index) => (
                      <FindingCard key={`${finding.rule_id}-${finding.file_path}-${finding.line}-${index}`} finding={finding as Finding} />
                    ))}
                  </div>
                )}
                {(check.tracked_sensitive?.length || check.untracked_sensitive?.length) ? (
                  <p className="mt-2 text-xs text-rose-700 dark:text-rose-300">Sensitive tracked files: {check.tracked_sensitive?.join(', ') || 'none'}; present but untracked: {check.untracked_sensitive?.join(', ') || 'none'}.</p>
                ) : null}
                {check.manifests && check.manifests.length > 0 && <p className="mt-2 text-xs text-slate-500">Manifests: {check.manifests.join(', ')} · Lockfiles: {check.lockfiles?.join(', ') || 'none found'}</p>}
              </details>
            ))}
          </div>
          <div className="mt-4 rounded-xl bg-slate-50 p-3 text-xs text-slate-600 dark:bg-slate-800/70 dark:text-slate-300">
            <p className="font-semibold">What this audit cannot prove</p>
            <ul className="mt-1 list-disc space-y-1 pl-5">{auditReport.limitations.map((item) => <li key={item}>{item}</li>)}</ul>
          </div>
        </section>
      )}

      {watch && (watch.tracked_sensitive.length > 0 || watch.untracked_sensitive.length > 0) && (
        <div className="rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm dark:border-amber-500/40 dark:bg-amber-500/10">
          <p className="flex items-center gap-2 font-semibold text-amber-800 dark:text-amber-300">
            <AlertTriangle className="h-4 w-4" /> Sensitive files on disk
          </p>
          {watch.tracked_sensitive.length > 0 && (
            <div className="mt-2">
              <p className="text-xs font-semibold uppercase tracking-wide text-amber-700 dark:text-amber-400">Tracked by Git (move these out and rotate the credentials)</p>
              <ul className="mt-1 space-y-0.5">
                {watch.tracked_sensitive.map((f) => (
                  <li key={f} className="mono text-xs text-amber-900 dark:text-amber-200">{f}</li>
                ))}
              </ul>
            </div>
          )}
          {watch.untracked_sensitive.length > 0 && (
            <div className="mt-2">
              <p className="text-xs font-semibold uppercase tracking-wide text-amber-700 dark:text-amber-400">Present but not ignored</p>
              <ul className="mt-1 space-y-0.5">
                {watch.untracked_sensitive.map((f) => (
                  <li key={f} className="mono text-xs text-amber-900 dark:text-amber-200">{f}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      <div>
        <h4 className="mb-2 flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
          <FileWarning className="h-4 w-4" /> Findings
          {findings.length > 0 && <span className="chip bg-rose-100 text-rose-700 dark:bg-rose-500/15 dark:text-rose-300">{findings.length}</span>}
        </h4>
        {findings.length === 0 ? (
          <p className="rounded-xl border border-dashed border-slate-300 px-4 py-6 text-center text-sm text-slate-500 dark:border-slate-700 dark:text-slate-400">
            {summary?.status === 'not_scanned'
              ? 'No scan results yet. Run a scan above to check this project.'
              : 'No findings in the latest scan.'}
          </p>
        ) : (
          <div className="space-y-2">
            {findings.map((f, i) => (
              <FindingCard key={`${f.rule_id}-${f.file_path}-${f.line}-${i}`} finding={f} />
            ))}
          </div>
        )}
      </div>

      {overview && overview.suggested_gitignore.length > 0 && (
        <div className="card p-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="text-sm font-semibold text-slate-900 dark:text-white">Protect secrets from Git</p>
              <p className="mt-0.5 max-w-2xl text-xs text-slate-500 dark:text-slate-400">
                RepoPilot can preview and add ignore rules without deleting local files. Real credentials still need to be rotated at their provider.
              </p>
            </div>
            <button className="btn-secondary" onClick={previewSafeGitignore} disabled={preparingIgnore || scanning !== null || auditing}>
              {preparingIgnore ? <Spinner /> : <ShieldCheck className="h-4 w-4" />}
              Preview safe fix
            </button>
          </div>
          <pre className="mono mt-2 overflow-x-auto rounded-lg bg-slate-100 p-3 text-xs text-slate-700 dark:bg-slate-800 dark:text-slate-300">
            {overview.suggested_gitignore.join('\n')}
          </pre>
        </div>
      )}

      <div>
        <button type="button" className="btn-ghost text-sm" onClick={() => setShowHistory((v) => !v)} aria-expanded={showHistory}>
          {showHistory ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
          <History className="h-4 w-4" /> Scan history ({scans.length})
        </button>
        {showHistory && (
          <div className="mt-2 overflow-x-auto">
            {scans.length === 0 ? (
              <p className="text-sm text-slate-500">No scans recorded yet.</p>
            ) : (
              <table className="w-full min-w-[520px] text-left text-sm">
                <thead className="text-xs uppercase tracking-wide text-slate-500 dark:text-slate-400">
                  <tr>
                    <th className="py-2 pr-3 font-medium">When</th>
                    <th className="py-2 pr-3 font-medium">Scope</th>
                    <th className="py-2 pr-3 font-medium">Tool</th>
                    <th className="py-2 pr-3 font-medium">Files</th>
                    <th className="py-2 pr-3 font-medium">Findings</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {scans.map((s) => (
                    <tr key={s.id}>
                      <td className="py-2 pr-3 text-slate-600 dark:text-slate-300">{formatDateTime(s.finished_at ?? s.started_at)}</td>
                      <td className="py-2 pr-3 capitalize text-slate-600 dark:text-slate-300">{s.scope}</td>
                      <td className="py-2 pr-3 text-slate-600 dark:text-slate-300">{s.tool}</td>
                      <td className="py-2 pr-3 text-slate-600 dark:text-slate-300">{s.files_scanned}</td>
                      <td className={`py-2 pr-3 font-medium ${s.findings_count > 0 ? 'text-rose-600 dark:text-rose-400' : 'text-emerald-600 dark:text-emerald-400'}`}>
                        {s.findings_count}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        )}
      </div>
      <PlanPreviewModal
        projectId={projectId}
        plan={ignorePlan}
        onClose={() => setIgnorePlan(null)}
        onPlanChange={setIgnorePlan}
        onApplied={handleSafeGitignoreApplied}
      />
    </div>
  );
}

function AuditCount({ label, value, tone }: { label: string; value: number; tone: 'rose' | 'amber' | 'emerald' }) {
  const style = tone === 'rose' ? 'text-rose-700 dark:text-rose-300' : tone === 'amber' ? 'text-amber-800 dark:text-amber-300' : 'text-emerald-700 dark:text-emerald-300';
  return <div className="rounded-xl border border-slate-200 px-3 py-2 dark:border-slate-800"><p className="text-xs text-slate-500">{label}</p><p className={`mt-0.5 text-xl font-bold ${style}`}>{value}</p></div>;
}
