export type PipelineStageKey = "inputs" | "processes" | "demand" | "solve";

export const FLOW_STAGES: Record<
  PipelineStageKey,
  { stepNum: string; label: string; title: string; detail: string; formula: string }
> = {
  inputs: {
    stepNum: "01",
    label: "Inputs",
    title: "1. Material, Energy & Service Inputs:",
    detail:
      "Add feedstock materials, components, regional grid electricity, thermal heat, or freight—or link unit processes from indexed EcoSpold v1 & openLCA databases.",
    formula: "Column j → Technosphere A",
  },
  processes: {
    stepNum: "02",
    label: "Processes",
    title: "2. Connected Exchanges & Conversions:",
    detail:
      "Link operations, co-products, and nested sub-diagrams across Cradle, Gate, Use, and Grave stages with continuous Pint physical unit resolution.",
    formula: "a_ij = flow_ij / ref_product_j",
  },
  demand: {
    stepNum: "03",
    label: "Demand",
    title: "3. Functional Unit & System Boundary:",
    detail:
      "Quantify the reference output delivered by your product system in vector f and toggle Cradle-to-Gate, Gate-to-Gate, or Cradle-to-Grave boundaries.",
    formula: "f = [0, …, FU, …]ᵀ",
  },
  solve: {
    stepNum: "04",
    label: "Solve",
    title: "4. Matrix Solve & Impact Aggregation:",
    detail:
      "Solve scaling vector s = A⁻¹f, accumulate biosphere inventory g = Bs, and compute characterized category scores h = Cg with zero hidden multipliers.",
    formula: "s = A⁻¹f · g = Bs · h = Cg",
  },
};

export interface ProductChapter {
  number: string;
  eyebrow: string;
  title: string;
  body: string;
  highlights: string[];
  image: string;
  alt: string;
  ctaLabel: string;
  ctaHref: string;
}

export const PRODUCT_CHAPTERS: ProductChapter[] = [
  {
    number: "Chapter 01 — Model",
    eyebrow: "Visual Process Graph",
    title: "Make complex systems visible.",
    body: "Build full product lifecycles directly on an inspectable canvas. Drag feedstock sources, processing units, transport legs, energy supplies, and waste treatments into clear system boundaries—including nested multi-tier sub-diagrams.",
    highlights: [
      "Semantic colors distinguish material, energy, product, emission, and avoided-credit flows",
      "Resizing foreground/background boundaries keeps scope responsibilities explicit",
      "Double-click any process block to open or author nested upstream flowcharts",
    ],
    image: "/assets/hero-supply.jpg",
    alt: "Structured industrial process supply network blending sustainability and engineering flow",
    ctaLabel: "Try Cradle-to-Gate Structure",
    ctaHref: "/app.html?blueprint=cradle_to_gate",
  },
  {
    number: "Chapter 02 — Analyse",
    eyebrow: "Database & Data Linking",
    title: "Connect the model to environmental data.",
    body: "Ground your flow quantities in indexed EcoSpold v1 & openLCA libraries, or blend measured primary plant data with background unit processes. Import structured CSV or Excel tables directly onto canvas edges.",
    highlights: [
      "Search local EcoSpold v1 & openLCA databases and inspect exchange tables before linking",
      "Switch freely between Hybrid DB-backed modeling and strict No-Database mode",
      "Evaluate 5-criterion Pedigree DQI metadata alongside Pint mass/energy checks",
    ],
    image: "/assets/canopy-lab.jpg",
    alt: "Environmental research glassware, plant fibers, and circular materials sample laboratory",
    ctaLabel: "Compare Platform Data Tools",
    ctaHref: "/why-ecolens.html",
  },
  {
    number: "Chapter 03 — Understand",
    eyebrow: "Traceable Verification",
    title: "Trace every result back to its source.",
    body: "Every footprint score expands straight into process hotspots, interactive Sankey ribbons, Scope 1/2/3 breakdowns, Monte Carlo uncertainty bands, and the exact Technosphere & Biosphere matrices.",
    highlights: [
      "Click any hotspot bar or table row to isolate that process node on the canvas",
      "Surface missing characterization factors explicitly instead of dropping them to zero",
      "Export ISO-aligned Markdown reports, structured CSVs, and openLCA JSON-LD bundles",
    ],
    image: "/assets/canopy-hydrology.jpg",
    alt: "Misty alpine watershed illustrating hydrological environmental impact cycles",
    ctaLabel: "Launch Analysis Workspace",
    ctaHref: "/app.html?template=granular_urea_boundaries",
  },
];

export const BENTO_CAPABILITIES = [
  {
    span: "lg:col-span-7",
    tag: "Visual Modeling",
    title: "Node-and-edge canvas with system boundaries & sub-diagrams",
    desc: "Drag steps, group parallel emissions cleanly, resize foreground boxes, and model multi-output co-products with physical or economic allocation.",
    metric: "6 Scopes",
  },
  {
    span: "lg:col-span-5",
    tag: "Guided Agent",
    title: "Offline-capable 4-layer LCA Agent",
    desc: "Move from plain-language prompts to an editable lifecycle plan, dynamic inputs, QA scorecard, and traceable matrix solve—zero LLM keys required.",
    metric: "Hybrid + No-DB",
  },
  {
    span: "lg:col-span-5",
    tag: "LCI Library",
    title: "Integrated EcoSpold & openLCA Explorer",
    desc: "Filter indexed unit processes by database, geography, and category; inspect exchanges; or import 1-tier / 2-tier upstream supply chains to canvas.",
    metric: "SQLite LCI Index",
  },
  {
    span: "lg:col-span-7",
    tag: "Matrix Transparency",
    title: "Inspectable Leontief matrix solver (s = A⁻¹f)",
    desc: "Examine Technosphere A, Biosphere B, Characterization C, and explicit missing-factor alerts rather than trusting black-box spreadsheets.",
    metric: "s = A⁻¹f · g = Bs · h = Cg",
  },
  {
    span: "lg:col-span-4",
    tag: "LCIA Indicators",
    title: "Multi-category evaluation",
    desc: "Evaluate 24 built-in LCIA categories across IPCC AR6, EF v3.1, and ReCiPe 2016 with optional normalization & weighting.",
    metric: "24 LCIA Categories",
  },
  {
    span: "lg:col-span-4",
    tag: "Attribution",
    title: "Hotspots, Sankey & Scope 1/2/3",
    desc: "Rank process drivers, spot avoided substitution credits, trace Sankey ribbons, and split operational vs. value-chain GHG emissions.",
    metric: "GHG Protocol Ready",
  },
  {
    span: "lg:col-span-4",
    tag: "Robustness & Portability",
    title: "Monte Carlo, Sensitivity & Export",
    desc: "Run DQI Monte Carlo simulations, one-at-a-time parameter sweeps, CSV/Excel table imports, and openLCA JSON-LD exports.",
    metric: "CSV · JSON-LD · MD",
  },
];

export const USE_CASE_STORIES = [
  {
    sector: "Illustrative Scenario · Manufacturing & CleanTech",
    title: "Plant Utilities & Semiconductor Cleanrooms",
    question: "Where do Scope 1 thermal gas boilers vs. Scope 2 fab electricity dominate gate-to-gate burden?",
    workflow: "Gate-to-Gate scaffold → metered energy flows → grid-region switcher → hotspot ranking",
    href: "/app.html?blueprint=gate_to_gate",
    cta: "Try Gate-to-Gate",
    image: "/assets/reel-industrial.jpg",
  },
  {
    sector: "Illustrative Scenario · Mobility & EV Systems",
    title: "Battery Packs, Traction Motors & Light alloys",
    question: "How do cathode refining, gigafactory power, and regional charging compare across EV lifetimes?",
    workflow: "Cradle-to-Grave graph → Pint mass balance gates → multi-category EF v3.1 solve",
    href: "/app.html?template=ev_battery_cradle_to_grave",
    cta: "Inspect EV Battery Study",
    image: "/assets/ev-cutaway-3d.jpg",
  },
  {
    sector: "Illustrative Scenario · Energy Systems",
    title: "Renewable vs. Regional Grid Infrastructure",
    question: "What is the per-kWh trade-off across embodied equipment vs. grid displacement?",
    workflow: "Infrastructure amortization helper → regional grid selection → sensitivity sweep",
    href: "/app.html?template=renewable_vs_grid_energy",
    cta: "Open Energy Canvas",
    image: "/assets/hero-renewable.jpg",
  },
  {
    sector: "Illustrative Scenario · Agri-Food & Vertical Farms",
    title: "Controlled-Environment Farming & Bio-Inputs",
    question: "How do LED photoperiod loads, fertilizer synthesis, and compost credits balance per kg crop?",
    workflow: "Vertical farm pipeline → fertilizer & water inventory → Scope 1/2/3 comparison",
    href: "/app.html?agent=1&prompt=Build%20an%20LCA%20of%20a%20vertical%20indoor%20farm",
    cta: "Draft Farm Model",
    image: "/assets/reel-agriculture.jpg",
  },
  {
    sector: "Illustrative Scenario · Sustainable Construction",
    title: "Mass Timber vs. Low-Clinker Structural Concrete",
    question: "How do CLT kiln drying and A1–A3 material choices reshape embodied building carbon?",
    workflow: "Cradle-to-Site boundaries → timber vs cement allocation → DQI sensitivity",
    href: "/app.html?blueprint=cradle_to_gate",
    cta: "Start Construction Scaffold",
    image: "/assets/reel-construction.jpg",
  },
  {
    sector: "Illustrative Scenario · Circularity & Recycling",
    title: "Closed-Loop Recovery & Avoided Burden Credits",
    question: "How does secondary scrap recovery offset primary raw material extraction safely inside negative scaling?",
    workflow: "Circular recycling structure → avoided substitution edge flag → baseline comparison",
    href: "/app.html?template=circular_aluminum_packaging",
    cta: "Try Circular Model",
    image: "/assets/hero-circular.jpg",
  },
];

export const TRANSPARENCY_PILLARS = [
  {
    code: "01 · MATRIX",
    title: "Leontief Technosphere & Biosphere Trace",
    body: "Every edge between processes populates matrix A, while elementary exchanges populate B. Solving s = A⁻¹f guarantees linear demand propagation including feedback loops.",
  },
  {
    code: "02 · BOUNDARY",
    title: "Explicit Functional Unit & Scope Staging",
    body: "Functional unit amount and reference node live in vector f. Switching Cradle-to-Gate, Gate-to-Gate, or Cradle-to-Grave dynamically dims out-of-scope stages.",
  },
  {
    code: "03 · PROVENANCE",
    title: "Named Process Citations & Local Snapshots",
    body: "Each step records whether quantities come from site measurements, literature, or indexed database processes with geography, license, and timestamp stamps.",
  },
  {
    code: "04 · VALIDATION",
    title: "Mass, Energy & Missing-Factor Gates",
    body: "Pint resolves unit conversions automatically, flags stoichiometric mass/energy imbalances, and warns explicitly if an emission lacks a characterization factor.",
  },
  {
    code: "05 · LCIA",
    title: "24 Built-in LCIA Categories + Normalization",
    body: "Switch live between IPCC AR6, EF v3.1, and ReCiPe 2016 categories, with optional per-indicator normalization and weighting factors.",
  },
  {
    code: "06 · UNCERTAINTY",
    title: "Pedigree DQI & Monte Carlo Propagation",
    body: "Score 5 data-quality dimensions per flow to compute geometric standard deviation and propagate uncertainty across repeated matrix solves.",
  },
];

export const FAQ_ITEMS = [
  {
    q: "How do Functional Unit (FU) and scaling vector s = A⁻¹f work?",
    a: "The Functional Unit defines the quantified reference output delivered by your product system (for example, 1 t granular urea or 1 kWh grid electricity). EcoLens places that demand in vector f and solves s = A⁻¹f so every upstream material, utility, and transport step scales automatically—including loops and avoided substitution credits.",
  },
  {
    q: "How does EcoLens separate GHG Scope 1, Scope 2, and Scope 3?",
    a: "Direct on-site emissions from operational facilities are classified as Scope 1, purchased grid electricity and thermal energy inputs fall under Scope 2, and upstream material supply chains, logistics, use phase, and end-of-life stages resolve to Scope 3—computed dynamically from node stages and exchange classifications.",
  },
  {
    q: "What happens if an elementary flow has no characterization factor?",
    a: "Instead of silently dropping uncharacterized exchanges to zero, EcoLens checks every solved inventory flow against the active impact method (IPCC AR6, EF v3.1, or ReCiPe 2016) and surfaces explicit warnings in Results and Show-the-Math whenever characterization factors are missing.",
  },
  {
    q: "How are mass balances, unit conversions, and uncertainty handled?",
    a: "Convertible physical units (kg, t, g, kWh, MJ, m³, tkm) are resolved automatically via Pint with explicit mismatch errors rather than silent raw-number fallbacks. Mass and energy conservation checks run continuously per process box, while 5-criterion Pedigree DQI scores drive Monte Carlo confidence intervals.",
  },
];
