export type Boot = {
  configured: boolean;
  data_root: string | null;
  suggestion: string;
  pointer_missing: boolean;
  cloud_enabled?: boolean;
  last_draft?: { id: string; title: string; case_id: string; case_title: string } | null;
  local_endpoint?: { id: string; base_url: string; model: string; enabled: boolean; kind: string } | null;
};

export type CaseBrief = {
  id: string;
  title: string;
  status: string;
  status_label: string;
  due_at: string | null;
  sensitivity: string;
  sensitivity_label: string;
  current_draft_id: string | null;
  tags: string[];
  updated_at: string;
};

export type Item = {
  id: string;
  case_id: string;
  title: string;
  due_at: string | null;
  status: string;
  status_label: string;
  draft_id: string | null;
};

export type Material = {
  id: string;
  filename: string;
  stored_path: string;
  source_path: string;
  kind: string;
  kind_label: string;
  sensitivity_override: string | null;
  effective_sensitivity: string;
  effective_sensitivity_label: string;
};

export type Training = {
  id: string;
  case_id: string;
  case_title: string;
  type: string;
  type_label: string;
  status: string;
  status_label: string;
  draft_id: string | null;
  input: string;
  output: string;
  takeaway: string;
  created_at: string;
  completed_at: string | null;
  model_endpoint_id: string;
  model_name: string;
};

export type CaseDetail = CaseBrief & {
  facts: string;
  judgment: string;
  sensitivity_reason: string | null;
  created_at: string;
  closed_at: string | null;
  items: Item[];
  drafts: { id: string; title: string; doc_kind: string; updated_at: string }[];
  materials: Material[];
  training: Training[];
};

export type TodayRow = {
  kind: "item" | "case_due";
  id: string;
  title: string;
  due_at: string | null;
  case_id: string;
  case_title: string;
  draft_id: string | null;
  suggest: string[];
};

export type Today = {
  date: string;
  overdue: TodayRow[];
  today: TodayRow[];
  upcoming: TodayRow[];
  unscheduled: TodayRow[];
};

export type DraftDetail = {
  id: string;
  case_id: string;
  case_title: string;
  title: string;
  doc_kind: string;
  doc_kind_label: string;
  recipient: string;
  signer: string;
  sign_date: string;
  body: string;
  body_path: string;
  updated_at: string;
  versions: { id: string; label: string; note: string; snapshot_path: string; created_at: string }[];
  exports: { id: string; format: string; path: string; created_at: string }[];
};

export type Endpoint = {
  id: string;
  kind: string;
  base_url: string;
  model: string;
  billing: string;
  enabled: boolean;
  approved_at: string | null;
  approved_note: string;
  has_api_key: boolean;
};

export type Settings = {
  import_roots: string[];
  cloud_enabled: boolean;
  last_draft_id: string | null;
  endpoints: Endpoint[];
};

export type AuditRow = {
  id: string;
  created_at: string;
  purpose: string;
  blocked: boolean;
  block_reason: string;
  success: boolean;
  intended_kind: string;
  actual_kind: string;
  char_count: number;
};
