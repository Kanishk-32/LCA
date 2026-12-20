export interface ProductModuleSpec {
  id: string;
  eyebrow: string;
  title: string;
  summary: string;
  image: string;
  imageAlt: string;
  capabilities: string[];
  ctaHref: string;
  ctaLabel: string;
}

export const PRODUCT_MODULES: ProductModuleSpec[] = [
  {
    id: "canvas",
    eyebrow: "01 · Visual Workspace",
    title: "Interactive Lifecycle Canvas & Boundaries",
    summary:
      "Construct product systems visually using semantic node types, resizable foreground/background boundary boxes, and double-click sub-diagram expansion for complex upstream processes.",
    image: "/assets/hero-supply.jpg",
    imageAlt: "Supply chain and process flow topology in visual canvas",
    capabilities: [
      "Node types: Source, Process, Transport, Product (Functional Unit), and Biosphere Output",
      "Semantic flow styling for materials (green), energy (amber), products (blue), emissions (rose), and avoided credits (lime)",
      "Nested child sub-graphs attached to foreground processes for multi-tier decomposition",
    ],
    ctaHref: "/app.html",
    ctaLabel: "Open Visual Canvas",
  },
  {
    id: "agent",
    eyebrow: "02 · Guided LCA Agent",
    title: "5-Step Structured Architecture & Scoping",
    summary:
      "Dockable Plan → Inputs → Build → QA → Result workflow that translates plain product descriptions into editable canvas models without locking you into opaque black-box text.",
    image: "/assets/canopy-lab.jpg",
    imageAlt: "Laboratory material analysis supporting guided inventory building",
    capabilities: [
      "Hybrid mode links stage candidates against indexed LCI database records",
      "No Database mode builds editable physics/engineering process pipelines even offline",
      "Generates assumption trace logs, missing-input prompts, and editable stage chips before building",
    ],
    ctaHref: "/app.html?agent=1",
    ctaLabel: "Launch Guided Agent",
  },
  {
    id: "databases",
    eyebrow: "03 · LCI Databases",
    title: "Local EcoSpold v1 & openLCA LCI Indexing",
    summary:
      "Search across imported and bundled LCI packs with database/category filtering, exchange inspection, unit compatibility preview, and direct process insertion onto the active canvas.",
    image: "/assets/hero-forest.jpg",
    imageAlt: "Forest ecosystem representing environmental inventory flows",
    capabilities: [
      "Compatible with EcoSpold v1 XML archives, openLCA JSON-LD / ZIP packs, and CSV/Excel sheets",
      "Inspect elementary & technosphere exchanges before binding to a foreground or background node",
      "Full desktop runtime supports local multi-gigabyte archives without browser upload limits",
    ],
    ctaHref: "/app.html",
    ctaLabel: "Explore Database Picker",
  },
  {
    id: "solver",
    eyebrow: "04 · Deterministic Solver",
    title: "Leontief Matrix Algebra, Pint Units & Balance QA",
    summary:
      "Every graph compiles deterministically into a square technology matrix A, biosphere intervention matrix B, and characterization matrix C—solving s = A⁻¹f cleanly.",
    image: "/assets/canopy-hydrology.jpg",
    imageAlt: "Hydrological flow measurements mirroring strict unit and balance validation",
    capabilities: [
      "Pint physical unit reconciliation automatically detects incompatible flow dimensions",
      "Pre-solve structural & mass/energy balance checks catch dangling flows or zero factors",
      "Supports negative avoided-burden/substitution scaling with clear UI warnings",
    ],
    ctaHref: "/methodology/",
    ctaLabel: "Read Matrix Math",
  },
  {
    id: "results",
    eyebrow: "05 · Impact Analytics",
    title: "Hotspots, Scope 1/2/3, Sankey & Monte Carlo",
    summary:
      "Inspect which process and exchange drives each environmental indicator, trace Scope 1/2/3 splits by system boundary placement, and evaluate pedigree uncertainty.",
    image: "/assets/hero-circular.jpg",
    imageAlt: "Closed-loop material recovery flow visualization",
    capabilities: [
      "Built-in LCIA methods including IPCC AR6 GWP100, EF v3.1 (10 of 16 categories shipped), and ReCiPe 2016",
      "Interactive hotspot contribution charts, multi-category breakdowns, and Sankey flow views",
      "Export reproducible project JSON, openLCA JSON-LD, or tabular CSV summaries",
    ],
    ctaHref: "/examples/",
    ctaLabel: "Browse Worked Examples",
  },
];

export interface WorkflowStageDetail {
  step: string;
  id: string;
  title: string;
  shortDesc: string;
  youControl: string[];
  ecolensChecks: string[];
  output: string;
}

export const WORKFLOW_STAGES: WorkflowStageDetail[] = [
  {
    step: "01",
    id: "define",
    title: "Define Functional Unit & Boundary",
    shortDesc:
      "Establish the reference output quantity (for example, 1 kg granular urea or 1 kWh electricity delivered) and enclose on-site operations inside the Foreground boundary.",
    youControl: [
      "Reference product name, target amount, and physical unit",
      "Choice of Cradle-to-Gate, Gate-to-Gate, Cradle-to-Grave, or Circular boundary",
      "Placement of nodes inside Foreground (Scope 1) vs. Background (Scope 2/3)",
    ],
    ecolensChecks: [
      "Validates functional unit dimension against downstream demand links",
      "Tracks boundary coordinates for deterministic Scope 1 / 2 / 3 attribution",
    ],
    output: "Demand vector f and scoped system boundary metadata",
  },
  {
    step: "02",
    id: "build",
    title: "Build the Process Topology",
    shortDesc:
      "Drag processes, transport legs, energy supplies, and waste treatments onto the canvas—or let the 5-step Guided Agent draft an initial editable graph.",
    youControl: [
      "Node creation, edge connections, quantities, and co-product allocation ratios",
      "Double-clicking foreground nodes to author nested upstream sub-diagrams",
      "Enabling optional negative scaling for recycling or avoided-burden credits",
    ],
    ecolensChecks: [
      "Continuous mass/energy balance inspection across connected edges",
      "Immediate detection of disconnected sinks, zero factors, or circular deadlocks",
    ],
    output: "Structured directed process graph with typed edges",
  },
  {
    step: "03",
    id: "connect",
    title: "Connect LCI Data & Parameters",
    shortDesc:
      "Bind abstract feedstock and utility blocks to real EcoSpold v1 or openLCA inventory processes, or attach site-measured emissions and parameter formulas.",
    youControl: [
      "Selecting verified LCI records in Hybrid mode or custom flows in No-DB mode",
      "Setting pedigree uncertainty scores and mathematical parameter expressions",
    ],
    ecolensChecks: [
      "Pint automatic unit conversion (for example MJ ↔ kWh, g ↔ kg) or mismatch flag",
      "Provenance tracking distinguishing measured foreground inputs vs. database factors",
    ],
    output: "Populated technosphere coefficients and biosphere exchange rows",
  },
  {
    step: "04",
    id: "calculate",
    title: "Compile & Solve the Leontief Matrix",
    shortDesc:
      "Compile flows into square matrix A, solve scaling vector s = A⁻¹f, compute total elementary inventory g = Bs, and characterize h = Cs.",
    youControl: [
      "Selecting target LCIA method (IPCC AR6 GWP100, EF v3.1, ReCiPe 2016, etc.)",
      "Triggering deterministic solve or Monte Carlo uncertainty sampling runs",
    ],
    ecolensChecks: [
      "Verifies matrix invertibility and unit consistency prior to numerical solve",
      "Cross-checked against closed-form analytical solves and Brightway (bw2calc) matrices",
    ],
    output: "Exact scaling factors s, total inventory g, and impact vector h",
  },
  {
    step: "05",
    id: "understand",
    title: "Inspect Hotspots, Scopes & Matrix Proof",
    shortDesc:
      "Translate numeric matrices into actionable clarity: pinpoint dominant unit processes, compare Scope 1/2/3 shares, trace Sankey flows, and export open JSON/CSV.",
    youControl: [
      "Switching views across Hotspot bar charts, Scopes, Multi-Category, Sankey, and Matrix Proof",
      "Exporting JSON, openLCA JSON-LD, or CSV reports for external verification",
    ],
    ecolensChecks: [
      "Exposes intermediate A, s, g, and C contributions without hidden aggregation",
      "Highlights warning conditions alongside impact totals",
    ],
    output: "Audit-ready environmental insight and portable open-format exports",
  },
];

export interface UseCaseDetail {
  id: string;
  sector: string;
  title: string;
  badge: string;
  boundary: string;
  image: string;
  summary: string;
  questions: string[];
  typicalInputs: string[];
  recommendedBlueprint: string;
  recommendedTemplate: string;
}

export const USE_CASE_DETAILS: UseCaseDetail[] = [
  {
    id: "manufacturing",
    sector: "Manufacturing Operations",
    title: "Thermal Utilities, Machining & Plant-Level Attribution",
    badge: "Illustrative Scenario",
    boundary: "Gate-to-Gate or Cradle-to-Gate",
    image: "/assets/hero-supply.jpg",
    summary:
      "Separate on-site combustion and process emissions (Scope 1) from purchased electricity (Scope 2) and incoming semi-finished metals or polymers (Scope 3).",
    questions: [
      "Does natural gas process heat or purchased grid electricity dominate plant impact?",
      "How sensitive is product footprint per unit to scrap yield and line utilization?",
    ],
    typicalInputs: ["Purchased grid electricity (kWh)", "Natural gas steam heat (MJ)", "Rolled aluminum/steel feedstock (kg)", "On-site VOC / CO2 stack flows"],
    recommendedBlueprint: "gate_to_gate",
    recommendedTemplate: "granular_urea_boundaries",
  },
  {
    id: "materials",
    sector: "Materials & Chemicals",
    title: "Multi-Stage Chemical Synthesis & Co-Product Allocation",
    badge: "Illustrative Scenario",
    boundary: "Cradle-to-Gate + Allocation",
    image: "/assets/canopy-lab.jpg",
    summary:
      "Model catalytic reaction chains, upstream hydrogen or petrochemical feedstocks, water consumption, and mass/economic allocation across primary products and co-products.",
    questions: [
      "Which synthesis step drives acidification, eutrophication, and climate impact?",
      "How does mass allocation vs. system expansion alter product-level intensity?",
    ],
    typicalInputs: ["Ammonia / monomer feedstock (kg)", "Process water & wastewater treatment", "Catalyst & steam utilities", "Direct stack NOx / N2O emissions"],
    recommendedBlueprint: "cradle_to_gate",
    recommendedTemplate: "granular_urea_boundaries",
  },
  {
    id: "energy",
    sector: "Energy & Grid Systems",
    title: "Regional Electricity Mix vs. On-Site Renewables",
    badge: "Illustrative Scenario",
    boundary: "WTT + Transmission Losses",
    image: "/assets/hero-renewable.jpg",
    summary:
      "Compare regional grid mixes with captive solar PV, wind, or battery buffering while keeping upstream embodied infrastructure impacts visible alongside operational losses.",
    questions: [
      "What fraction of footprint comes from embodied PV modules vs. grid backup?",
      "How do transmission and distribution losses scale per kWh delivered?",
    ],
    typicalInputs: ["Grid generation mix (kWh)", "Solar PV / inverter infrastructure", "Substation & T&D losses (%)", "Battery storage throughput"],
    recommendedBlueprint: "cradle_to_gate",
    recommendedTemplate: "renewable_vs_grid_energy",
  },
  {
    id: "circularity",
    sector: "Circularity & Recycling",
    title: "Avoided-Burden Credits & Secondary Material Recovery",
    badge: "Illustrative Scenario",
    boundary: "Cradle-to-Grave + EOL Credit",
    image: "/assets/hero-circular.jpg",
    summary:
      "Model collection, sorting, re-melting, landfill residuals, and negative substitution edges that explicitly credit displaced virgin primary production.",
    questions: [
      "Do collection transport and re-processing energy outweigh virgin material credits?",
      "What recovery yield threshold yields a net benefit across climate and resource depletion?",
    ],
    typicalInputs: ["Post-consumer scrap collection (tkm)", "Optical sorting & re-melting (kWh)", "Substitution credit: virgin metal (-kg)", "Residual landfill rejection"],
    recommendedBlueprint: "circular_reuse",
    recommendedTemplate: "circular_aluminum_packaging",
  },
  {
    id: "research",
    sector: "Research & Education",
    title: "Inspectable Matrix Math, Uncertainty & Peer Verification",
    badge: "Illustrative Scenario",
    boundary: "Full Parameterized Matrix",
    image: "/assets/canopy-hydrology.jpg",
    summary:
      "Teach and audit Leontief LCA math without opaque wrappers: view matrix A, scaling vector s = A⁻¹f, Pint unit checks, pedigree uncertainty distributions, and JSON-LD exports.",
    questions: [
      "How does foreground measurement uncertainty propagate via Monte Carlo sampling?",
      "Can students inspect exact unit conversions and openLCA JSON-LD exports?",
    ],
    typicalInputs: ["Formula parameters (e.g. efficiency, yield)", "Pedigree DQI matrix ratings", "Custom elementary flows", "Monte Carlo trial count (N)"],
    recommendedBlueprint: "cradle_to_grave",
    recommendedTemplate: "ev_battery_cradle_to_grave",
  },
];

export const LEARN_GUIDES = [
  {
    title: "Choosing a Functional Unit (FU)",
    summary:
      "Always define the reference output around delivered function—not arbitrary mass. For example, compare lighting per lumen-hour or packaging per 1,000 filled units so durability differences stay fair.",
    tag: "ISO 14040 Core",
  },
  {
    title: "Foreground vs. Background System Boundaries",
    summary:
      "Place site-controlled equipment and direct fuel combustion inside Foreground (Scope 1), purchased grid utilities in Scope 2, and upstream raw material extraction or third-party haulage in Background (Scope 3).",
    tag: "Scope Integrity",
  },
  {
    title: "Avoided-Burden & Negative Substitution Edges",
    summary:
      "Use negative edge scaling only when recovered co-products or scrap demonstrably displace primary production elsewhere. Inspect avoided-credit badges carefully so credits are never double-counted.",
    tag: "Circularity Modeling",
  },
  {
    title: "Pedigree Data Quality & Monte Carlo Ranges",
    summary:
      "Early screening data carry wider uncertainty than metered plant measurements. Attach pedigree scores (reliability, completeness, temporal, geographical, technological correlation) to visualize credible intervals.",
    tag: "Uncertainty QA",
  },
];
