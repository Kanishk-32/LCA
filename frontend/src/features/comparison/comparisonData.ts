export type ComparisonCategory = "all" | "modeling" | "transparency" | "ecosystem";

export interface ComparisonRow {
  id: string;
  dimension: string;
  category: Exclude<ComparisonCategory, "all">;
  ecolens: string;
  openlca: string;
  simapro: string;
  sphera: string;
  brightway: string;
  detail: string;
}

export interface SourceCitation {
  name: string;
  url: string;
  checked: string;
  note: string;
}

export const COMPARISON_ROWS: ComparisonRow[] = [
  {
    id: "interface",
    dimension: "Modeling Interface",
    category: "modeling",
    ecolens: "Node-and-edge canvas, nested sub-diagrams & resizable boundaries",
    openlca: "Desktop form editors + interactive Model Graph (openLCA 2)",
    simapro: "Inventory trees in Craft + SimaPro Flow web interface",
    sphera: "Graphical plans & flow diagrams (desktop & cloud)",
    brightway: "Python API (bw2data / bw2calc) & notebooks (CLI/code-first)",
    detail: "Each platform targets a different workflow: visual flow graphs (ECO Lens, openLCA 2, Sphera), tree/cloud UI (SimaPro), or programmable Python (Brightway 2.5).",
  },
  {
    id: "guided_agent",
    dimension: "Guided / AI Assistance",
    category: "modeling",
    ecolens: "Offline Agent (intent gate, BOM routes, DB multi-hop & No-DB mode)",
    openlca: "Manual linking + Jython/IPC automation scripts",
    simapro: "AI Model Builder in SimaPro Cloud (private workspace drafts)",
    sphera: "Parameterized scenario models & managed templates",
    brightway: "Custom Python automation scripts",
    detail: "ECO Lens includes an offline deterministic planner with optional LLM fallback, while SimaPro Cloud provides an integrated AI Model Builder.",
  },
  {
    id: "matrix_math",
    dimension: "Calculation Engine",
    category: "transparency",
    ecolens: "Leontief B · (A⁻¹ f), Scope 1/2/3 & inspectable matrix trace",
    openlca: "Full matrix solver, contribution trees & Sankey",
    simapro: "Full matrix solver & process network analysis",
    sphera: "Full industrial matrix solver & scenario parameters",
    brightway: "Sparse matrix algebra (bw2calc / matrix_utils) in Python",
    detail: "All five tools solve matrix-based inventory and characterization systems rather than simple scalar multipliers.",
  },
  {
    id: "qa_checks",
    dimension: "Validation & QA",
    category: "transparency",
    ecolens: "11 automated checks (mass/energy balance, units, CFs, A/B/C grade)",
    openlca: "Built-in process & product-system validation checks",
    simapro: "Model checks plus Share & Collect review workflows",
    sphera: "Balance & scenario diagnostics",
    brightway: "User-defined Python tests & schema validation",
    detail: "ECO Lens automatically blocks unit mismatches and surfaces balance, double-counting, and characterization warnings.",
  },
  {
    id: "uncertainty",
    dimension: "Uncertainty & Credits",
    category: "transparency",
    ecolens: "Monte Carlo (250–2,000 runs), Pedigree DQI & avoided credits",
    openlca: "Monte Carlo simulation & parameter uncertainty",
    simapro: "Monte Carlo simulation & uncertainty analysis",
    sphera: "Monte Carlo & parameter sensitivity analysis",
    brightway: "Fast sparse Monte Carlo & datapackage propagation",
    detail: "Standard matrix tools all support Monte Carlo uncertainty propagation; ECO Lens also checks for overlapping recycling credits.",
  },
  {
    id: "formats",
    dimension: "Supported Formats",
    category: "ecosystem",
    ecolens: "EcoSpold v1, openLCA JSON-LD / .zip, CSV/XLSX, native JSON",
    openlca: "Native JSON-LD, .zolca, EcoSpold 1 & 2, ILCD, Excel",
    simapro: "SimaPro CSV & licensed ecoinvent system models",
    sphera: "Managed LCA Content (MLC) & standard exchange formats",
    brightway: "ecoinvent, datapackages & Python importers (bw2io)",
    detail: "ECO Lens imports openLCA JSON-LD and EcoSpold v1 archives and exports valid openLCA JSON-LD and CSV.",
  },
  {
    id: "deployment",
    dimension: "Deployment & License",
    category: "ecosystem",
    ecolens: "Web + macOS/Windows Desktop; PolyForm-Noncommercial-1.0.0",
    openlca: "Desktop + IPC / Collaboration Server; MPL 2.0 (free open source)",
    simapro: "Desktop (Craft) & Cloud; commercial & academic licenses",
    sphera: "Desktop & SpheraCloud; commercial enterprise licensing",
    brightway: "Python ecosystem; BSD 3-Clause (free open source)",
    detail: "Third-party LCI databases remain governed by their own publisher licenses across all platforms.",
  },
];

export const VERIFIED_SOURCES: SourceCitation[] = [
  {
    name: "GreenDelta / openLCA 2",
    url: "https://www.openlca.org/",
    checked: "Dec 17, 2026",
    note: "Model Graph, JSON-LD / EcoSpold 1–2 / .zolca support, IPC server, MPL 2.0 license.",
  },
  {
    name: "PRé Sustainability / SimaPro",
    url: "https://simapro.com/",
    checked: "Dec 17, 2026",
    note: "Craft & Flow editions, Share & Collect, Cloud AI Model Builder, ecoinvent integration.",
  },
  {
    name: "Sphera LCA for Experts (GaBi)",
    url: "https://sphera.com/",
    checked: "Dec 17, 2026",
    note: "Formerly GaBi; Managed LCA Content (MLC), SpheraCloud, and scenario modeling.",
  },
  {
    name: "Brightway 2.5",
    url: "https://docs.brightway.dev/",
    checked: "Dec 17, 2026",
    note: "Modular Python matrix libraries (bw2data, bw2calc, matrix_utils) under BSD 3-Clause.",
  },
];

export const ECOLENS_CAPABILITY_METRICS = [
  { label: "Lifecycle Scopes", value: "6", detail: "Cradle-to-gate, grave, gate-to-gate & circular" },
  { label: "Impact Indicators", value: "24", detail: "IPCC AR6, EF v3.1, ReCiPe 2016 & CML" },
  { label: "Agent BOM Routes", value: "54+", detail: "8 archetypes, 3 playbooks & multi-hop DB" },
  { label: "ISO QA Gates", value: "11", detail: "Units, balances, CFs, provenance & DB check" },
] as const;
