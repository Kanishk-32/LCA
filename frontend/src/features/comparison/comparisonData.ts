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
  calculators: string;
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
    dimension: "Primary Modeling Interface",
    category: "modeling",
    ecolens: "Interactive node-and-edge flow canvas with nested sub-diagrams & resizable boundaries",
    openlca: "Desktop form editors plus graph modeler (openLCA 2)",
    simapro: "Tabular inventory trees + SimaPro Flow web UI",
    sphera: "Graphical plans & flow diagrams (desktop & cloud)",
    brightway: "Code-driven Python API & Jupyter notebooks (no native GUI)",
    calculators: "Linear web forms or spreadsheet questionnaires",
    detail:
      "EcoLens lets engineers inspect upstream chains visually on a single canvas without writing code or navigating multi-window database forms.",
  },
  {
    id: "guided_agent",
    dimension: "Guided / AI-Assisted Modeling",
    category: "modeling",
    ecolens:
      "Built-in 4-layer offline Agent (Intent/Imaginary gate, 54 BOM routes, Multi-Hop DB unpacking & No-Database mode)",
    openlca: "Manual process linking and parameter scripts",
    simapro: "AI Model Builder available in Cloud editions",
    sphera: "Managed templates & parameterized scenarios",
    brightway: "Custom Python automation or community packages",
    calculators: "Prompted emission-factor lookup only",
    detail:
      "EcoLens defaults to deterministic semantic + database exchange discovery (zero API tokens required) and refuses to invent emissions for fictional inputs.",
  },
  {
    id: "matrix_math",
    dimension: "Calculation Engine & Matrix Inspection",
    category: "transparency",
    ecolens:
      "Explicit Leontief matrix solver B · (A⁻¹ f), IPCC AR6 / EF v3.1 / ReCiPe / CML indicators, & inspectable matrix trace",
    openlca: "Full matrix LCA solver with contribution trees & Sankey",
    simapro: "Full matrix solver with network & Monte Carlo views",
    sphera: "Full industrial matrix solver with scenario parameters",
    brightway: "Matrix algebra (A, B, C) customizable directly in Python",
    calculators: "Opaque multiplication factors (activity × scalar factor)",
    detail:
      "Every EcoLens flow carries unit compatibility checks, source provenance, and direct Level-2 matrix contribution tracing.",
  },
  {
    id: "qa_checks",
    dimension: "Automated Quality & Balance Diagnostics",
    category: "transparency",
    ecolens: "11 automated ISO-aligned QA checks (mass/energy balance, missing CFs, provenance, sanity bounds, A/B/C grade)",
    openlca: "Built-in model validation checks",
    simapro: "Checks & manual review tools (depends on edition)",
    sphera: "Balance & scenario diagnostics",
    brightway: "User-defined assertions in Python",
    calculators: "Input validation only; no mass/energy balance physics check",
    detail:
      "EcoLens blocks solving when unit mismatches occur and warns visibly when mass balances drift or characterization factors are missing.",
  },
  {
    id: "uncertainty",
    dimension: "Uncertainty & Avoided Credits",
    category: "transparency",
    ecolens: "Monte Carlo simulation (250–2,000 runs) + negative-scaling recycling / substitution credits",
    openlca: "Monte Carlo simulation & parameter uncertainty",
    simapro: "Monte Carlo simulation supported",
    sphera: "Monte Carlo & parameter analysis supported",
    brightway: "High-speed Monte Carlo & datapackage propagation",
    calculators: "Usually single point estimates without uncertainty intervals",
    detail:
      "EcoLens propagates pedigree-matrix data quality scores into 5th–95th percentile intervals alongside negative avoided-burden credits.",
  },
  {
    id: "formats",
    dimension: "Data Ecosystem & Formats",
    category: "ecosystem",
    ecolens: "EcoSpold v1 (.xml/.zip), openLCA JSON-LD / .zip, CSV/Excel tabular & parameter import, JSON export",
    openlca: "Native JSON-LD, EcoSpold 1 & 2, ILCD, plus Collaboration Server",
    simapro: "Native ecoinvent system models (depends on license) & SimaPro CSV",
    sphera: "Managed LCA Content (MLC / GaBi data) & standard exchanges",
    brightway: "ecoinvent, datapackages & custom Python importers",
    calculators: "Proprietary static factor tables",
    detail:
      "EcoLens bridges starter LCI datasets with openLCA JSON-LD / EcoSpold v1 archives and exports valid openLCA JSON-LD & CSV.",
  },
  {
    id: "deployment",
    dimension: "Deployment, Cost & Licensing",
    category: "ecosystem",
    ecolens:
      "Browser Web App + Offline Desktop (.dmg / .exe); PolyForm-Noncommercial-1.0.0 (free noncommercial use)",
    openlca: "Cross-platform Desktop + IPC server; MPL Open Source (free)",
    simapro: "Desktop & Cloud SaaS; commercial per-seat / educational tiers",
    sphera: "Desktop & SpheraCloud; commercial enterprise licensing",
    brightway: "Python package ecosystem; BSD Open Source (free)",
    calculators: "Web SaaS; varies (free to commercial subscription)",
    detail:
      "Note: Third-party proprietary LCI databases (such as licensed commercial datasets) remain governed by their own provider agreements.",
  },
];

export const VERIFIED_SOURCES: SourceCitation[] = [
  {
    name: "GreenDelta / openLCA 2 Documentation",
    url: "https://www.openlca.org/",
    checked: "Dec 16, 2026",
    note: "openLCA 2 graph modeler, JSON-LD, EcoSpold support, IPC server, and MPL open-source license.",
  },
  {
    name: "PRé Sustainability / SimaPro",
    url: "https://simapro.com/",
    checked: "Dec 16, 2026",
    note: "SimaPro Flow, Cloud & Desktop editions, AI Model Builder, ecoinvent licensing, and Monte Carlo features.",
  },
  {
    name: "Sphera LCA for Experts (GaBi)",
    url: "https://sphera.com/",
    checked: "Dec 16, 2026",
    note: "Managed LCA Content (MLC), SpheraCloud enterprise integration, and parameterized scenario modeling.",
  },
  {
    name: "Brightway LCA Framework",
    url: "https://docs.brightway.dev/",
    checked: "Dec 16, 2026",
    note: "Python matrix engine (A, B, C), Brightway 2 / 2.5 datapackages, Monte Carlo, and BSD open-source license.",
  },
];

export const ECOLENS_CAPABILITY_METRICS = [
  { label: "Lifecycle Boundaries", value: "6", detail: "Cradle-to-gate, gate-to-gate, cradle-to-grave & circular" },
  { label: "Built-in Impact Indicators", value: "24", detail: "IPCC AR6, EF v3.1, ReCiPe 2016 & CML categories" },
  { label: "Sector Engineering Routes", value: "54+", detail: "8 sector archetypes, 2 playbooks & 54 product BOMs" },
  { label: "ISO-Aligned QA Gates", value: "11", detail: "Balance, unit, completeness, provenance & DB cross-check" },
] as const;
