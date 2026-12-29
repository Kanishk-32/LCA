import type { AgentSession, ProjectDiagram, QaSummary } from "../../api/types";

export interface AgentMessageItem {
  role: "agent" | "user" | "system";
  text: string;
}

export interface AgentQuestionChoice {
  id: string;
  label: string;
  hint?: string;
}

export interface AgentQuestion {
  id: string;
  text: string;
  term?: string;
  why?: string;
  type: "choice" | "number" | "range" | "text";
  unit_options?: string[];
  choices?: AgentQuestionChoice[];
  default?: { value: string | number; unit?: string; source?: string };
}

export interface AgentExplanation {
  headline: string;
  total_impact: number;
  impact_per_unit: number;
  impact_unit: string;
  grade?: string;
  stage_breakdown?: Array<{
    node_id: string;
    node_name: string;
    node_type: string;
    ghg_scope?: string;
    impact: number;
    share_pct: number;
    top_flows?: Array<{
      flow: string;
      amount: number;
      unit: string;
      impact: number;
      avoided?: boolean;
      source?: string;
      data_type?: string;
    }>;
  }>;
  hotspots?: Array<{
    node_id: string;
    node_name: string;
    impact: number;
    share_pct: number;
    ghg_scope?: string;
  }>;
  scopes?: Array<{ scope: string; label: string; impact: number; share_pct: number; unit?: string }>;
  category_impacts?: Array<{ method_name: string; category: string; impact: number; unit: string }>;
  uncertainty?: { mean: number; p5: number; p95: number; cv_pct: number } | null;
  db_reference?: {
    db_id: string;
    name: string;
    geography?: string;
    unit: string;
    xcheck?: { db_value: number; delta_pct: number; method?: string } | null;
  } | null;
  sector_benchmark?: {
    sector: string;
    method: string;
    sample_count: number;
    p25_kg_co2e: number;
    median_kg_co2e: number;
    p75_kg_co2e: number;
  } | null;
  inventory_flows?: Array<{
    flow: string;
    from: string;
    to: string;
    amount: number;
    unit: string;
    impact: number;
    data_type?: string;
    source?: string;
  }>;
  provenance_summary?: { counts?: Record<string, number> };
  goal_scope_summary?: {
    intended_application?: string;
    audience?: string;
    functional_unit?: string;
    boundary_scope?: string;
    grid_region?: string;
    method?: string;
    comparative_assertion?: boolean;
  };
  reconciliation?: {
    box_sum: number;
    total_impact: number;
    delta: number;
    reconciled: boolean;
  };
  data_quality_register?: {
    measured?: number;
    database_or_calculated?: number;
    estimated?: number;
    generic?: number;
    illustrative_assumptions?: number;
    zero_or_missing_flows?: number;
    missing_provenance_edges?: number;
  };
  formula_audit?: Array<{
    label: string;
    formula: string;
    source?: string;
  }>;
  limitations_register?: string[];
  what_ifs?: string[];
}

export interface Measurement {
  name: string;
  current: number;
  unit: string;
  low: number;
  high: number;
  swing: number;
  impact_unit: string;
  source?: string;
  basis: string;
  parameter?: boolean;
}

export interface AgentTurnResponse {
  diagram_changed: boolean;
  review_questions: AgentQuestion[];
  measurements: Measurement[];
  session: AgentSession;
  messages: AgentMessageItem[];
  question?: AgentQuestion | null;
  diagram?: ProjectDiagram | null;
  qa?: QaSummary | null;
  explanation?: AgentExplanation | null;
  done: boolean;
}

export interface WorkspaceAgentBridge {
  syncDiagram: (diagram: ProjectDiagram, initial?: boolean) => void;
  canApply: () => boolean;
  getBaseline: () => ProjectDiagram | null;
  getActiveDiagram: () => ProjectDiagram | null;
  saveBaseline: () => void;
  notifyToast: (message: string) => void;
  getProjectName: () => string;
}

declare global {
  interface Window {
    __ECOLENS_AGENT_BRIDGE__?: WorkspaceAgentBridge;
    __ECOLENS_AGENT_CTRL__?: {
      toggle: (forceOpen?: boolean | null) => void;
      startPrompt: (promptText: string, dataMode?: "hybrid" | "no_database") => void;
    };
  }
}
