export const SPLITS = ["dev", "heldout", "practice", "mixed", "unknown"] as const;
export type Split = (typeof SPLITS)[number];
export const SPLIT_LABEL: Record<Split, string> = {
  dev: "Dev",
  heldout: "Held-out",
  practice: "Practice (not judged)",
  mixed: "Mixed",
  unknown: "Unknown",
};

export type SourceRef = { project: string; path: string; line: number | null; commit: string; url: string };

export type ProjectSummary = {
  name: string;
  commit: string;
  commit_time: string | null;
  branch: string;
  fork_of: string | null;
  imported_at: string;
  files: Record<string, number>;
  coverage: { results_md: [number, number]; summary_json: [number, number] };
  runs_by_split: Partial<Record<Split, number>>;
  results: number;
  incidents: { all: number; own: number };
};

export type RunSummary = {
  id: number;
  name: string;
  title: string | null;
  kind: string;
  split: Split;
  date: string | null;
  date_source: string | null;
  verdict: string | null;
  verdict_source: SourceRef | null;
  n_results: number;
  truncated: number;
  source: SourceRef;
};

export type RunList = { project: string; total: number; counts: Record<Split, number>; items: RunSummary[] };

export type ResultRow = {
  id: number;
  kind: string;
  name: string;
  value: number;
  value_text: string;
  unit: string | null;
  threshold: number | null;
  threshold_text: string | null;
  ok: boolean | null;
  comparator: string | null;
  split: Split;
  context: string | null;
  quote: string;
  source: SourceRef;
};

export type RunDetail = RunSummary & {
  project: string;
  results_by_split: Partial<Record<Split, number>>;
  results: ResultRow[];
};

export type SourceFile = {
  project: string;
  path: string;
  commit: string;
  last_commit: string | null;
  last_commit_date: string | null;
  size: number;
  status: string;
  n_lines: number | null;
  inherited: boolean;
  error: string | null;
  text: string | null;
  reason: string | null;
};

export const ROOT_CAUSE_STATUSES = ["confirmed", "partial", "not_confirmed", "unstated"] as const;
export type RootCauseStatus = (typeof ROOT_CAUSE_STATUSES)[number];

export type IncidentBrief = {
  id: number;
  project: string;
  ext_id: string;
  date: string | null;
  date_raw: string | null;
  robot: string | null;
  symptom: string;
  root_cause: string;
  root_cause_status: RootCauseStatus;
  inherited: boolean;
  source: SourceRef;
  rank?: number;
  similarity?: number;
  score?: number;
};
export type IncidentList = { total: number; items: IncidentBrief[]; search: string | null };
export type IncidentDetail = IncidentBrief & {
  env: string | null;
  evidence: unknown;
  fix_commits: string[];
  test_added: string | null;
  logs: unknown;
  extra: Record<string, unknown>;
  inherited_from: { id: number; project: string; ext_id: string; source: SourceRef } | null;
  group_id: number | null;
};
export type SimilarList = { incident: number; model: string | null; items: IncidentBrief[] };
export type TimelineBucket = { week: string; project: string; status: RootCauseStatus; count: number };
export type Timeline = { buckets: TimelineBucket[]; undated: number };
export type IncidentGroup = {
  id: number;
  method: string;
  threshold: number;
  model: string;
  size: number;
  projects: string[];
  mean_similarity: number;
  label: string | null;
  members: IncidentBrief[];
};
export type GroupList = { groups: IncidentGroup[]; note: string };
