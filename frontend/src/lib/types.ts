export const SPLITS = [
  "dev",
  "heldout",
  "test_split",
  "practice",
  "mixed",
  "unknown",
] as const;
export type Split = (typeof SPLITS)[number];
export const SPLIT_LABEL: Record<Split, string> = {
  dev: "Dev",
  heldout: "Held-out",
  test_split: "Test split (dataset)",
  practice: "Practice (not judged)",
  mixed: "Mixed",
  unknown: "Unknown",
};

/** Tooltip of each split tag (the run's own reason, when known, is shown instead). */
export const SPLIT_HELP: Record<Split, string> = {
  dev: "development set: used while building and tuning",
  heldout: "held-out: committed before the run and never tuned on",
  test_split:
    "dataset test split (train / val / test) as written in the committed doc; not a held-out set: this project " +
    "predates the rule 'held-out = committed before the run, never tuned on'",
  practice: "practice run: not judged",
  mixed: "the document has sections of several splits",
  unknown: "no split stated in the committed files",
};

export type SourceRef = {
  project: string;
  path: string;
  line: number | null;
  commit: string;
  url: string;
};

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
  split_source?: string;
  split_reason?: string | null;
  date: string | null;
  date_source: string | null;
  verdict: string | null;
  verdict_source: SourceRef | null;
  n_results: number;
  truncated: number;
  source: SourceRef;
};

export type RunList = {
  project: string;
  total: number;
  counts: Record<Split, number>;
  items: RunSummary[];
};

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

export const ROOT_CAUSE_STATUSES = [
  "confirmed",
  "partial",
  "not_confirmed",
  "unstated",
] as const;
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
export type IncidentList = {
  total: number;
  items: IncidentBrief[];
  search: string | null;
};
export type IncidentDetail = IncidentBrief & {
  env: string | null;
  evidence: unknown;
  fix_commits: string[];
  test_added: string | null;
  logs: unknown;
  extra: Record<string, unknown>;
  inherited_from: {
    id: number;
    project: string;
    ext_id: string;
    source: SourceRef;
  } | null;
  group_id: number | null;
};
export type SimilarList = {
  incident: number;
  model: string | null;
  items: IncidentBrief[];
};
export type TimelineBucket = {
  week: string;
  project: string;
  status: RootCauseStatus;
  count: number;
};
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

export const WHATIF_LABEL = "WHAT-IF, not a result";
export type WhatifCond = {
  value_path: string;
  value: unknown;
  cmp: string;
  threshold: string;
  original_threshold: unknown;
  whatif_threshold: unknown;
  original_ok: boolean | null;
  whatif_ok: boolean | null;
};
export type WhatifItem = {
  key: string;
  name?: string;
  status: "rescored" | "fixed" | "not_rescorable";
  original: boolean | null;
  rescored: boolean | null;
  flipped: boolean;
  conds: WhatifCond[];
  note?: string;
  source?: SourceRef;
};
export type WhatifOutput = {
  label: typeof WHATIF_LABEL;
  id?: number;
  adapter: "A1" | "A3";
  family: string | null;
  parity: { ok: boolean; failures: { item: string; reason: string }[] };
  verdict: { original: string | null; rescored: string | null; note?: string };
  thresholds: Record<
    string,
    { original: unknown; whatif: unknown; used: boolean }
  >;
  changed: Record<string, { original: unknown; whatif: unknown }>;
  unused_thresholds: string[];
  items: WhatifItem[];
  run: { id: number; title: string | null; split: string };
  source: SourceRef;
};
export type WhatifRunRow = {
  run_id: number;
  project: string;
  path: string;
  title: string | null;
  split: string;
  family: string | null;
  verdict: string | null;
  parity_ok: boolean;
  parity_failures: { item: string; reason: string }[];
  items: number;
  rescorable: number;
};

export type Cards = {
  results: number;
  incidents_own: number;
  runs: number;
  projects: number;
  runs_by_split: Partial<Record<Split, number>>;
};
export type WeekCount = { week: string; project: string; count: number };
export type HeldoutVerdict = {
  project: string;
  run_id: number;
  date: string | null;
  set: string;
  passed: number;
  total: number;
  source: SourceRef;
};
export type Overview = {
  cards: Cards;
  results_per_week: WeekCount[];
  results_undated: number;
  incidents_undated: number;
  incidents_per_week: WeekCount[];
  heldout_verdicts: HeldoutVerdict[];
  heldout_note: string;
};
export type ActivityEvent = {
  time: string;
  job: number;
  kind: "import" | "embed";
  project: string;
  trigger: string;
  text: string;
  commit?: string | null;
  numbers_checked?: number | null;
  numbers_ok?: number | null;
};
export type RunningJob = {
  id: number;
  kind: string;
  project: string | null;
  trigger: string;
  started: string | null;
  progress: {
    phase?: string;
    project?: string | null;
    files_done?: number;
    files_total?: number;
    numbers_checked?: number;
  } | null;
};
export type Status = {
  now: string;
  last_update: string | null;
  auto_import: boolean;
  auto_import_every_s: number;
  queued: number;
  running: RunningJob | null;
  projects: { name: string; commit: string; imported_at: string }[];
};

/** One retrieved source of an Ask RoboForge answer (backend rag/retrieve.py Source + its [S#] id). */
export type AskSource = {
  id: string;
  chunk_id: number;
  project: string;
  path: string;
  line_start: number;
  line_end: number;
  heading: string | null;
  text: string;
  kind: string;
  split: string | null;
  commit: string;
  also_in: string[];
  score: number;
};

export type AskResponse = {
  question: string;
  found: boolean;
  answer: string;
  reason: "weak_retrieval" | "llm" | "guard" | null;
  cited: AskSource[];
  sources: AskSource[];
  guard: { ok: boolean; retried: boolean; violations: string[] } | null;
  retrieval: {
    top_bm25: number;
    top_cosine: number;
    projects: string[] | null;
  };
  model: string;
  prompt_version: string;
  latency_s: number;
  llm_s: number;
  cached: boolean;
};

export type AskError = {
  found: false;
  error: string;
  message: string;
  answer: null;
  reason: "error";
};

export function sourceUrl(s: {
  project: string;
  path: string;
  commit: string;
  line_start: number;
}): string {
  return `/source/${encodeURIComponent(s.project)}/${s.path.split("/").map(encodeURIComponent).join("/")}?commit=${s.commit}#L${s.line_start}`;
}
