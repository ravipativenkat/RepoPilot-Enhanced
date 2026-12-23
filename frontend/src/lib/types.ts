export type Severity = 'critical' | 'high' | 'medium' | 'low';

export interface SeverityCounts {
  critical: number;
  high: number;
  medium: number;
  low: number;
}

export interface Guidance {
  type: string;
  explanation: string;
  rotate_steps: string[];
  env_hint: string | null;
}

export interface Finding {
  id?: number;
  scan_id?: number;
  rule_id: string;
  category: string;
  severity: Severity;
  file_path: string;
  line: number;
  masked_excerpt: string;
  commit_sha?: string | null;
  guidance?: Guidance;
}

export interface ScanSummary {
  status: 'not_scanned' | 'clean' | 'review' | 'action_required';
  findings_count: number;
  severity_counts: SeverityCounts;
  last_scan_at: string | null;
  scan_id: number | null;
  scope: string | null;
}

export interface SecurityScan {
  id: number;
  project_id: number;
  scope: string;
  status: string;
  tool: string;
  started_at: string | null;
  finished_at: string | null;
  files_scanned: number;
  skipped_files: number;
  findings_count: number;
  severity_counts: SeverityCounts;
  findings?: Finding[];
  notes?: string[];
}

export interface SecurityAuditFinding {
  rule_id: string;
  category: string;
  severity: Severity;
  file_path: string;
  line: number;
  masked_excerpt: string;
  commit_sha?: string | null;
}

export interface SecurityAuditCheck {
  id: string;
  title: string;
  severity: Severity;
  status: 'passed' | 'finding' | 'manual_review';
  summary: string;
  findings: SecurityAuditFinding[];
  tracked_sensitive?: string[];
  untracked_sensitive?: string[];
  manifests?: string[];
  lockfiles?: string[];
}

export interface SecurityAudit {
  status: 'clear' | 'review_required' | 'action_required';
  checked_at: string;
  files_reviewed: number;
  scan_ids: number[];
  counts: { finding: number; manual_review: number; passed: number };
  checks: SecurityAuditCheck[];
  limitations: string[];
  notes: string[];
}

export interface IntegrationReview {
  base_branch: string;
  contributor_branch: string;
  status: 'blocked' | 'review_required' | 'ready_for_human_review';
  merge_preview_available: boolean;
  worktree_clean: boolean;
  dirty_files: string[];
  changed_files: { base: string[]; contributor: string[] };
  overlapping_files: string[];
  conflicts: string[];
  missing_relative_imports: { file_path: string; line: number; reference: string }[];
  summary: string;
  note: string;
}

export interface LanguageInfo {
  name: string;
  files?: number;
  confidence: number;
  evidence?: string;
}

export interface FrameworkInfo {
  name: string;
  category: string;
  confidence: number;
  evidence: string[];
}

export interface ConfigIssue {
  code: string;
  severity: 'critical' | 'warning' | 'info';
  message: string;
}

export interface Detection {
  primary_language: string | null;
  languages: LanguageInfo[];
  frameworks: FrameworkInfo[];
  project_types: string[];
  dependency_managers: string[];
  dependencies_count?: number;
  manifests_found?: string[];
  lockfiles?: string[];
  env_vars?: string[];
  git: {
    available: boolean;
    is_repo: boolean;
    branch: string | null;
    has_commits: boolean;
    dirty: boolean;
    changes: number;
    remotes: { name: string; url: string }[];
    user_configured: boolean;
    user_name: string | null;
    user_email: string | null;
    last_commit: { sha: string; author: string; date: string; subject: string } | null;
  };
  documentation: Record<string, any>;
  tests: { has_tests: boolean; test_files: number; test_dirs: string[]; frameworks: string[] };
  ci: Record<string, boolean>;
  gitignore: { present: boolean; covers_env: boolean; entries_count: number };
  env_files: { present: string[]; examples: string[]; tracked?: string[] };
  structure: {
    top_level: { name: string; type: 'file' | 'dir' }[];
    file_count: number;
    dir_count: number;
    total_size: number;
    truncated: boolean;
    code_files: number;
  };
  config_issues: ConfigIssue[];
  has_overrides?: boolean;
  notes?: string;
}

export interface CompletenessItem {
  id: string;
  title: string;
  category: 'required' | 'recommended' | 'optional' | 'not_applicable';
  present: boolean;
  weight: number;
  earned: number;
  why: string;
  detail: string | null;
  auto_fix: string | null;
}

export interface Completeness {
  score: number;
  grade: string;
  earned: number;
  possible: number;
  items: CompletenessItem[];
  counts: { present?: number; applicable?: number; missing_required?: number; missing_recommended?: number; missing_optional?: number };
}

export interface ProjectSummary {
  id: number;
  name: string;
  path: string;
  description: string;
  primary_language: string | null;
  languages: string[];
  frameworks: string[];
  project_types: string[];
  dependency_managers: string[];
  readiness_score: number | null;
  readiness_grade: string;
  is_git_repo: boolean;
  default_branch: string;
  github_full_name: string | null;
  github_html_url: string | null;
  github_visibility: string | null;
  issues_count: number;
  attention_reasons: string[];
  needs_attention: boolean;
  created_at: string;
  updated_at: string;
  last_scanned_at: string | null;
}

export interface ProjectDetail extends ProjectSummary {
  detection: Detection;
  overrides: {
    primary_language?: string;
    frameworks?: string[];
    dependency_managers?: string[];
    notes?: string;
  };
  completeness: Completeness;
  security: ScanSummary;
}

export interface Directory {
  id: number;
  path: string;
  label: string;
  created_at: string;
}

export interface PlanFile {
  path: string;
  artifact: string;
  action: 'create' | 'update' | 'unchanged';
  approved: boolean;
  reason: string;
  content: string;
  existing_hash: string | null;
  new_hash: string;
  diff: string;
}

export interface Plan {
  id: string;
  project_id: number;
  kind: string;
  status: string;
  created_at: string;
  applied_at: string | null;
  options: Record<string, any>;
  files: PlanFile[];
}

export interface GitStatus {
  git_installed: boolean;
  is_repo: boolean;
  branch: string | null;
  staged: string[];
  unstaged: string[];
  untracked: string[];
  has_commits: boolean;
  user: { configured: boolean; name: string | null; email: string | null };
  remotes: { name: string; url: string }[];
  upstream: string | null;
  commits_ahead: number;
  recent_commits: { sha: string; author: string; email: string; date: string; subject: string }[];
}

export interface SecurityOverview {
  project_id: number;
  summary: ScanSummary;
  latest_scan: SecurityScan | null;
  watchlist: { tracked_sensitive: string[]; untracked_sensitive: string[]; ignored_ok: boolean };
  suggested_gitignore: string[];
  gitleaks: { installed: boolean };
}

export interface AuditEntry {
  id: number;
  timestamp: string;
  project_id: number | null;
  action: string;
  status: string;
  summary: string;
  details: Record<string, any>;
  error: string | null;
}

export interface DashboardData {
  total_projects: number;
  connected_repositories: number;
  projects_requiring_attention: number;
  attention_projects: { project_id: number; name: string; readiness_score: number | null; reasons: string[]; security_status: string }[];
  security_warnings: SeverityCounts;
  projects_scanned: number;
  average_readiness: number | null;
  open_tasks: number;
  pending_pull_requests: number;
  team_members: number;
  recent_operations: AuditEntry[];
}

export interface SettingsValues {
  default_branch: string;
  default_repository_visibility: string;
  git_executable: string;
  operating_mode: string;
  monitoring_enabled: boolean;
}

export interface SettingsView {
  values: SettingsValues;
  operating_modes: string[];
  allowed_origins: string[];
  api_token_required: boolean;
  data_dir: string;
}

export interface ToolsStatus {
  git: { installed: boolean; version: string | null; executable: string };
  gh: { installed: boolean };
  gitleaks: { installed: boolean; version: string | null };
  ruff: { installed: boolean };
  eslint: { installed: boolean };
}

export interface GitHubStatus {
  cli_available: boolean;
  cli_version: string | null;
  authenticated: boolean;
  profile_active: boolean;
  account_id: string | null;
  token_source: string | null;
  account: string | null;
  message: string | null;
}
