export type RoleName = "admin" | "teacher" | "auditor" | "planner";

export type TabId = "personas" | "delta" | "isolation" | "handoff" | "failure" | "traces" | "users";

export interface AuthUser {
  id: string;
  username: string;
  email: string;
  display_name: string;
  role: RoleName;
  enabled: boolean;
  allowed_modules: TabId[];
  permissions: string[];
  created_at: string;
  updated_at: string;
}

export interface Persona {
  id: string;
  key: string;
  display_name: string;
  objective: string;
  tone: string;
  hard_constraints: string[];
  version: number;
  enabled: boolean;
}

export interface TextMetrics {
  word_count: number;
  sentence_count: number;
  syllable_count: number;
  reading_level_fk: number | null;
  reading_level_note: string;
  jargon_list_version: string;
  jargon_count: number;
  jargon_terms_found: Record<string, number>;
}

export interface RunResult {
  id: string;
  task_type: string;
  input_text: string;
  provider_mode: string;
  status: string;
  total_steps: number;
  retry_count: number;
  token_budget: number;
  tokens_used: number;
  aggregate_metrics: Record<string, any>;
  result_payload: Record<string, any>;
  error_summary: string | null;
  created_by_user_id?: string | null;
  created_by_role?: string | null;
}

export interface TraceEvent {
  id: string;
  run_id: string;
  correlation_id: string;
  event_type: string;
  step: number;
  role: string | null;
  session_id: string | null;
  timestamp: string;
  duration_ms: number;
  provider: string | null;
  model: string | null;
  retry_number: number;
  tokens_estimate: number;
  safe_summary: Record<string, any>;
  validation_status: string | null;
  error_category: string | null;
}

export interface ManagedUser {
  id: string;
  username: string;
  email: string;
  display_name: string;
  role: RoleName;
  enabled: boolean;
  created_at: string;
  updated_at: string;
}
