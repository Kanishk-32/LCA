export type ThemeMode = "dark" | "light";
export type DataMode = "hybrid" | "no_database";
export type NodeType = "source" | "process" | "transport" | "waste" | "product" | "environment" | "boundary";
export type LifecycleStage = "cradle" | "gate" | "use" | "grave";
export type FlowKind = "material" | "energy" | "emission";

export interface FunctionalUnit {
  node?: string;
  amount: number;
  unit: string;
  product?: string;
  reference_flow?: string;
}

export interface ProjectNode {
  id: string;
  type: NodeType;
  name: string;
  stage?: LifecycleStage;
  ghg_scope?: string;
  x: number;
  y: number;
  width?: number;
  height?: number;
  notes?: string;
  source?: string;
  sub_diagram?: Record<string, unknown> | null;
}

export interface ProjectEdge {
  id: string;
  from: string;
  to: string;
  flow: string;
  kind: FlowKind;
  amount: number;
  unit: string;
  avoided?: boolean;
  source?: string;
  data_type?: string;
}

export interface ProjectMetadata {
  id?: string;
  name: string;
  scope: string;
  method: string;
  grid_region?: string | null;
  custom_grid_co2_per_mwh?: number | null;
  custom_grid_source?: string | null;
  functional_unit: FunctionalUnit;
  data_status?: string;
}

export interface ProjectDiagram {
  project: ProjectMetadata;
  nodes: ProjectNode[];
  edges: ProjectEdge[];
  parameters?: Array<Record<string, unknown>>;
  /** Project-file schema version; older files are upgraded on load. */
  schema_version?: number;
}

export interface DbCandidate {
  db_id: string;
  process_id: string;
  name: string;
  geography: string;
  unit: string;
  category?: string;
  score: number;
  reason?: string;
}

export interface QaGateResult {
  id: string;
  status: "pass" | "warn" | "fail" | "na";
  message: string;
  details?: Record<string, unknown>;
}

export interface QaSummary {
  valid: boolean;
  completeness_pct: number;
  grade: "A" | "B" | "C" | "Blocked";
  reasons: string[];
  gates: QaGateResult[];
}

export interface AgentSession {
  session_id: string;
  diagram?: ProjectDiagram | null;
  answers?: Array<{qid: string; value: string | number; unit?: string; origin: string; evidence?: string; measured?: boolean}>;
  assumptions?: Array<{id: string; text: string; value: unknown; unit?: string; source: string; why?: string; effect?: string}>;
  log?: Array<{step: string; summary: string}>;
  phase: string;
  data_mode: DataMode;
  prompt: string;
  archetype_id: string;
  playbook_id?: string | null;
  functional_unit: FunctionalUnit;
  boundary: { scope: string; region: string; method: string; headline_category?: string };
  plan?: { title: string; product_name: string; blueprint_id: string; stages: Array<Record<string, unknown>>; approved: boolean; rationale?: string } | null;
  db_candidates: DbCandidate[];
  selected_db_ref?: DbCandidate | null;
  dynamic_questions?: Array<Record<string, unknown>>;
  multihop_exchanges?: Array<Record<string, unknown>>;
  clarify_options?: string[];
  interaction_kind?: string;
  llm_usage?: Record<string, unknown>;
  qa?: QaSummary | null;
  scenarios: Array<Record<string, unknown>>;
}

export interface AppConfig {
  default_method: string;
  default_scope: string;
  default_unit: string;
  desktop_dmg_filename: string;
  desktop_dmg_url: string;
  desktop_win_filename: string;
  desktop_win_url: string;
}
