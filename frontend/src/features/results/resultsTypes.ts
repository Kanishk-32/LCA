import type { ProjectDiagram } from "../../api/types";

export type ResultsTabId = "hotspots" | "sankey" | "explain" | "level2" | "compare" | "report";

export interface BoxContribution {
  node_id: string;
  node_name: string;
  node_type: string;
  ghg_scope?: string;
  scope_detail?: string;
  impact: number;
  share_pct?: number;
}

export interface FlowContribution {
  flow: string;
  source_node: string;
  target_node: string;
  scaled_amount: number;
  unit: string;
  impact: number;
}

export interface ScopeCategoryItem {
  label: string;
  impact: number;
  share_pct?: number;
}

export interface ClimateScopesData {
  impact_unit: string;
  scope_1_impact: number;
  scope_2_impact: number;
  scope_3_impact: number;
  scope_1_2_impact: number;
  scope_3_upstream_impact: number;
  scope_3_downstream_impact: number;
  scope_1_share_pct?: number;
  scope_2_share_pct?: number;
  scope_3_share_pct?: number;
  scope_1_2_share_pct?: number;
  categories?: ScopeCategoryItem[];
}

export interface CategoryImpactItem {
  category: string;
  method_name: string;
  group_label?: string;
  total_impact: number;
  impact_unit: string;
  normalized_impact?: number | null;
  weighted_score?: number | null;
  weight_factor?: number | null;
}

export interface NormalizationWeightingData {
  active?: boolean;
  total_weighted_score?: number | null;
}

export interface CalculationSolution {
  method_id: string;
  method_name: string;
  total_impact: number;
  impact_unit: string;
  uncharacterized_flows?: string[];
  credited_steps?: string[];
}

export interface CalculationResult {
  solution: CalculationSolution;
  functional_unit_amount?: number;
  functional_unit_unit?: string;
  impact_per_unit?: number;
  site_specific_share_pct?: number;
  warnings?: string[];
  climate_scopes?: ClimateScopesData;
  scope_breakdown?: ClimateScopesData;
  category_impacts?: CategoryImpactItem[];
  normalization_weighting?: NormalizationWeightingData;
  contributions: {
    by_box?: BoxContribution[];
    by_flow?: FlowContribution[];
  };
}

export interface CalculationPayload {
  data_notice?: string;
  stamp?: Record<string, unknown> | null;
  result: CalculationResult;
}

export interface ResultsSyncPayload {
  viewMode: string;
  resultsTab: ResultsTabId;
  heatmapEnabled: boolean;
  calculation: CalculationPayload | null;
  diagram: ProjectDiagram | null;
}

export interface ResultsBridge {
  focusNode: (nodeId: string) => void;
  backToCanvas: () => void;
  setResultsTab: (tabId: ResultsTabId) => void;
  toggleHeatmap: () => void;
  runCalculate: () => void;
  renderLegacySubTab: (tabId: Exclude<ResultsTabId, "hotspots">, containerEl: HTMLElement) => void;
  renderStampHtml: (stamp: Record<string, unknown>) => string;
}

declare global {
  interface Window {
    __ECOLENS_RESULTS_BRIDGE__?: ResultsBridge;
    __ECOLENS_RESULTS_CTRL__?: {
      sync: (payload: ResultsSyncPayload) => void;
    };
  }
}
