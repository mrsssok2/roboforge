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
