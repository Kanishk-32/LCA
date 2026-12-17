import type { ProjectDiagram } from "../../api/types";

export interface DbSourceMeta {
  id: string;
  name: string;
  format: string;
  indexed: boolean;
  process_count?: number;
  method_count?: number;
  category_count?: number;
  note?: string;
}

export interface DbMethodMeta {
  id: string;
  name: string;
  categories?: Array<Record<string, unknown>>;
}

export interface DbMetaResponse {
  databases: DbSourceMeta[];
  methods: DbMethodMeta[];
  geographies?: string[];
  categories?: string[];
}

export interface DbProcessSummary {
  db_id: string;
  process_id: string;
  name: string;
  geography?: string;
  category?: string;
  amount: number;
  unit: string;
}

export interface DbExchangeRow {
  flow_name: string;
  category?: string;
  amount: number;
  unit: string;
  is_input: boolean;
  is_elementary: boolean;
  provider_name?: string;
  provider_db_id?: string;
}

export interface DbProcessDetail extends DbProcessSummary {
  sub_category?: string;
  time_period?: string;
  technology?: string;
  included_processes?: string;
  general_comment?: string;
  exchanges?: DbExchangeRow[];
  benchmarks?: Record<string, number>;
}

export interface DbSolveCategoryScore {
  category_name: string;
  total_impact: number;
  unit: string;
  benchmark_impact?: number | null;
}

export interface DbSolveResponse {
  primary_category?: string;
  lcia_method_id: string;
  lcia_method_name: string;
  functional_unit_amount: number;
  functional_unit: string;
  linked_process_count?: number;
  residual_error?: number;
  warnings?: string[];
  category_scores: DbSolveCategoryScore[];
  top_processes?: Array<{
    name: string;
    geography?: string;
    scaling_factor: number;
    unit: string;
    impact: number;
    share_pct?: number;
  }>;
  top_elementary_flows?: Array<{
    flow_name: string;
    compartment?: string;
    amount: number;
    unit: string;
    impact: number;
  }>;
}

export interface DbCatalogEntry {
  id: string;
  name: string;
  region: string;
  processes_hint: string;
  description: string;
  url: string;
  direct_zip?: boolean;
}

export interface DatabasesModalOpenOptions {
  onImportDiagram: (diagram: ProjectDiagram) => void;
  fallbackMethod?: string;
  searchLimit?: number;
  maxUploadMb?: number;
}

export interface DatabasesBridge {
  notifyToast: (message: string) => void;
}

declare global {
  interface Window {
    __ECOLENS_DATABASES_CTRL__?: {
      open: (options: DatabasesModalOpenOptions) => void;
      close: () => void;
    };
    __ECOLENS_DATABASES_BRIDGE__?: DatabasesBridge;
  }
}
