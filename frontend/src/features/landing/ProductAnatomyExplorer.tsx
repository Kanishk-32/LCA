import { ArrowRight, Bot, Layers } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { type KeyboardEvent, useRef, useState } from "react";
import { CANOPY_EASE } from "../../components/site/motion";
import { Button } from "../../design-system";

export interface AnatomyHotspot {
  id: string;
  label: string;
  shortTag: string;
  xPct: number;
  yPct: number;
  stage: string;
  scopeRole: string;
  summary: string;
  flows: Array<{ label: string; kind: "material" | "energy" | "emission" | "credit" }>;
  agentPrompt: string;
  templateId: string;
}

export interface AnatomyDomain {
  id: string;
  name: string;
  subtitle: string;
  image: string;
  imageAlt: string;
  defaultTemplate: string;
  hotspots: AnatomyHotspot[];
}

export const ANATOMY_DOMAINS: AnatomyDomain[] = [
  {
    id: "ev",
    name: "Electric Vehicle (7 Parts)",
    subtitle: "Click any component on the 3D cutaway chassis to inspect its LCI flows, Scope role, and recovery\u00a0credits.",
    image: "/assets/ev-cutaway-3d.jpg",
    imageAlt: "Isometric 3D cutaway of electric vehicle battery, aluminum chassis, twin drive motors, wheels, and charging bay",
    defaultTemplate: "ev_battery_cradle_to_grave",
    hotspots: [
      {
        id: "battery",
        label: "Underfloor Lithium-Ion Battery Pack",
        shortTag: "Battery Pack",
        xPct: 45,
        yPct: 55,
        stage: "Cradle-to-Gate · Cell Dry Room & Active Minerals",
        scopeRole: "Scope 3 (Refining & Cathode) + Scope 2 (Cell Factory Power)",
        summary:
          "NMC/LFP cathode synthesis, lithium carbonate, synthetic graphite anode, and dry-room humidity control dominate embodied pack manufacturing burden.",
        flows: [
          { label: "Cathode active material & lithium (kg)", kind: "material" },
          { label: "Dry-room electricity (kWh)", kind: "energy" },
          { label: "Refining & solvent air emissions", kind: "emission" },
          { label: "Hydrometallurgical metal credit (-kg)", kind: "credit" },
        ],
        agentPrompt: "Build an LCA for a 75 kWh lithium-ion EV battery pack from cell manufacturing to recycling",
        templateId: "ev_battery_cradle_to_grave",
      },
      {
        id: "front_motor",
        label: "Front Permanent-Magnet Drive Motor",
        shortTag: "Front E-Motor",
        xPct: 73,
        yPct: 60,
        stage: "Gate Manufacturing · Copper Stator & Power Inverter",
        scopeRole: "Scope 1 (Machining) + Scope 3 (Copper & Rare Earths)",
        summary:
          "High-purity copper stator windings, silicon-carbide switches, electrical steel laminations, and rare-earth magnets carry heavy per-kg extraction footprints.",
        flows: [
          { label: "Copper & neodymium alloy (kg)", kind: "material" },
          { label: "CNC & rotor assembly (kWh)", kind: "energy" },
          { label: "Semiconductor cleanroom gases", kind: "emission" },
        ],
        agentPrompt: "Build a cradle-to-gate LCA of a permanent magnet synchronous EV traction motor",
        templateId: "ev_battery_cradle_to_grave",
      },
      {
        id: "rear_motor",
        label: "Rear Induction Drive & Inverter",
        shortTag: "Rear Inverter",
        xPct: 29,
        yPct: 42,
        stage: "Gate Assembly · Dual-Axle Torque Electronics",
        scopeRole: "Scope 3 (PCB & Aluminum Housing) + Scope 2 (Final Trim)",
        summary:
          "Cast aluminum inverter enclosure, PCB boards, and copper busbars connect DC battery storage directly to regenerative rear-axle torque.",
        flows: [
          { label: "Die-cast aluminum housing & PCB (kg)", kind: "material" },
          { label: "Solder reflow & burn-in power (kWh)", kind: "energy" },
          { label: "End-of-life copper recovery (-kg)", kind: "credit" },
        ],
        agentPrompt: "Build a cradle-to-gate LCA of a dual-motor automotive traction inverter",
        templateId: "ev_battery_cradle_to_grave",
      },
      {
        id: "chassis",
        label: "Aluminum Spaceframe & Panoramic Canopy",
        shortTag: "Body Frame",
        xPct: 55,
        yPct: 24,
        stage: "Cradle-to-Gate · Smelting, Extrusion & Glass Tempering",
        scopeRole: "Scope 3 (Primary vs. Secondary Ingot Share)",
        summary:
          "Transitioning structural rails from coal-smelted primary ingot to hydro-powered or closed-loop recycled aluminum cuts glider footprint sharply.",
        flows: [
          { label: "Extruded aluminum & laminated glass (kg)", kind: "material" },
          { label: "Heat-treatment thermal gas (MJ)", kind: "energy" },
          { label: "Pressing scrap closed-loop credit (-kg)", kind: "credit" },
        ],
        agentPrompt: "Compare primary vs recycled aluminum automotive body frame in EcoLens",
        templateId: "circular_aluminum_packaging",
      },
      {
        id: "hvac",
        label: "Thermal Heat Pump & Cabin System",
        shortTag: "Cabin & HVAC",
        xPct: 43,
        yPct: 33,
        stage: "Gate + Use Phase · Cold-Weather Range Overhead",
        scopeRole: "Scope 1 (Refrigerant Leakage) + Scope 2 (Heating Load)",
        summary:
          "Integrated cabin/battery heat pumps reduce winter electricity draw per km while requiring strict refrigerant GWP containment.",
        flows: [
          { label: "Brazed heat-exchanger aluminum (kg)", kind: "material" },
          { label: "Auxiliary climate draw (kWh/100km)", kind: "energy" },
          { label: "Fugitive refrigerant trace (g CO2e)", kind: "emission" },
        ],
        agentPrompt: "Build an LCA for an EV cabin heat pump and thermal management valve assembly",
        templateId: "cradle_to_grave",
      },
      {
        id: "front_wheel",
        label: "Forged Alloy Wheels, Tires & Front Brakes",
        shortTag: "Wheels & Brakes",
        xPct: 64,
        yPct: 76,
        stage: "Use Phase · Rolling Resistance & Particle Abrasion",
        scopeRole: "Scope 1 (Direct Particulate Abrasion) + Scope 3 (Rubber/Alloy)",
        summary:
          "Low-rolling-resistance tire compounds save lifetime driving kWh while regenerative braking reduces brake-pad dust by more than half.",
        flows: [
          { label: "Natural & synthetic rubber compound (kg)", kind: "material" },
          { label: "Curing & alloy forging heat (MJ)", kind: "energy" },
          { label: "Non-exhaust tire wear particulates (kg)", kind: "emission" },
        ],
        agentPrompt: "Build a cradle-to-grave LCA of passenger EV wheels and low-rolling tires",
        templateId: "cradle_to_grave",
      },
      {
        id: "charging",
        label: "Grid Charging Port & End-of-Life Recovery",
        shortTag: "Grid & EOL",
        xPct: 19,
        yPct: 49,
        stage: "Use + Grave · Electricity Grid Mix & Second-Life Cells",
        scopeRole: "Scope 2 (Charging Electricity) + Avoided Virgin Credit",
        summary:
          "Charging grid intensity drives lifetime operating emissions, while stationary battery reuse and dismantling credits recover critical minerals.",
        flows: [
          { label: "Lifetime charging electricity (kWh)", kind: "energy" },
          { label: "Regional power generation emissions", kind: "emission" },
          { label: "Recycled pack & alloy credit (-kg)", kind: "credit" },
        ],
        agentPrompt: "Compare EV grid charging over 200,000 km between solar renewables and coal grid",
        templateId: "renewable_vs_grid_energy",
      },
    ],
  },
  {
    id: "agrifood",
    name: "Indoor Vertical Farm (4 Parts)",
    subtitle: "Inspect how controlled-environment farming distributes impacts across LED spectra, vertical racks, HVAC dehumidification, and water loops.",
    image: "/assets/reel-agriculture.jpg",
    imageAlt: "Vertical indoor hydroponic conservatory with multi-tiered crop racks",
    defaultTemplate: "granular_urea_boundaries",
    hotspots: [
      {
        id: "lighting",
        label: "High-Efficacy Grow LED Spectrum Bar",
        shortTag: "LED Lighting",
        xPct: 33,
        yPct: 24,
        stage: "Gate Operations · Daily Photoperiod Load",
        scopeRole: "Scope 2 (Purchased Electricity vs. Rooftop Solar PPA)",
        summary:
          "LED photon efficacy (µmol/J) and utility grid mix govern electricity footprint per kg of harvested leafy crops.",
        flows: [
          { label: "Aluminum LED heat sinks (kg)", kind: "material" },
          { label: "Photoperiod electricity (kWh)", kind: "energy" },
        ],
        agentPrompt: "Build an LCA of 1 kg leafy greens produced in an indoor vertical farm",
        templateId: "renewable_vs_grid_energy",
      },
      {
        id: "racks",
        label: "Multi-Tier Hydroponic Structural Racks",
        shortTag: "Crop Racks",
        xPct: 58,
        yPct: 50,
        stage: "Infrastructure Amortization · Galvanized Steel & Trays",
        scopeRole: "Scope 3 (Capital Equipment Amortized Over 10 Years)",
        summary:
          "Amortizing galvanized steel racking and food-grade growing channels per annual crop yield highlights long-lived circular hardware.",
        flows: [
          { label: "Galvanized rack steel & PP trays (kg)", kind: "material" },
          { label: "End-of-life tray recycling (-kg)", kind: "credit" },
        ],
        agentPrompt: "Build an LCA of multi-tier hydroponic rack infrastructure",
        templateId: "cradle_to_gate",
      },
      {
        id: "climate",
        label: "Conservatory Dehumidification & HVAC",
        shortTag: "Climate HVAC",
        xPct: 76,
        yPct: 24,
        stage: "Gate Utility · Latent Moisture & Airflow Control",
        scopeRole: "Scope 2 (Chiller Load) + Waste Heat Recovery",
        summary:
          "Evapotranspiration dehumidification competes with lighting for peak energy draw; waste-heat recovery into district heating slashes net burden.",
        flows: [
          { label: "Chiller & air-handling electricity (kWh)", kind: "energy" },
          { label: "Recovered heat offset (-MJ)", kind: "credit" },
        ],
        agentPrompt: "Evaluate heat-recovery dehumidification in controlled-environment farming",
        templateId: "renewable_vs_grid_energy",
      },
      {
        id: "water",
        label: "Closed Recirculating Fertigation Loop",
        shortTag: "Water & Nutrients",
        xPct: 40,
        yPct: 74,
        stage: "Cradle Inputs · Mineral NPK & Bio-Compost",
        scopeRole: "Scope 3 (Fertilizer Synthesis) + On-Site Eutrophication",
        summary:
          "Recirculating drip solution saves 90%+ water versus open field irrigation while careful dosing minimizes nitrate runoff.",
        flows: [
          { label: "NPK nutrients & coco substrate (kg)", kind: "material" },
          { label: "Spent biomass compost offset (-kg)", kind: "credit" },
        ],
        agentPrompt: "Build an LCA of closed-loop hydroponic cultivation with nutrient tracking",
        templateId: "granular_urea_boundaries",
      },
    ],
  },
  {
    id: "architecture",
    name: "Mass Timber Building (4 Parts)",
    subtitle: "Inspect structural timber panels, rooftop solar integration, foundations, and forestry sourcing across building lifecycle modules A1–C4.",
    image: "/assets/reel-construction.jpg",
    imageAlt: "Mass-timber and concrete low-carbon architectural facade in evergreens",
    defaultTemplate: "circular_aluminum_packaging",
    hotspots: [
      {
        id: "clt_walls",
        label: "Cross-Laminated Timber (CLT) Wall Assemblies",
        shortTag: "CLT Facade",
        xPct: 48,
        yPct: 46,
        stage: "A1–A3 Product Stage · Kiln Drying & Lamination",
        scopeRole: "Scope 3 (Mill Haulage & Adhesive) + Biogenic Storage Track",
        summary:
          "Biomass-fired kilns and PUR structural adhesives determine A1–A3 embodied emissions per m² floor plate.",
        flows: [
          { label: "Kiln-dried spruce/pine lumber (m³)", kind: "material" },
          { label: "Finger-joint & press heat (MJ)", kind: "energy" },
          { label: "Salvage reuse credit (-kg)", kind: "credit" },
        ],
        agentPrompt: "Build an A1-A3 LCA of cross-laminated timber wall panels",
        templateId: "circular_aluminum_packaging",
      },
      {
        id: "glazing_roof",
        label: "Triple Glazing & Cantilevered Roof",
        shortTag: "Roof & Glazing",
        xPct: 64,
        yPct: 24,
        stage: "Building Envelope · Solar Shading & Aluminum Mullions",
        scopeRole: "Scope 3 (Flat Glass & Frame) + Operational Envelope Savings",
        summary:
          "Triple-pane low-emissivity glazing trades modest upfront glass intensity for decades of lower heating demand.",
        flows: [
          { label: "Argon triple-glazed units (m²)", kind: "material" },
          { label: "Annual HVAC demand savings (-kWh)", kind: "credit" },
        ],
        agentPrompt: "Compare double vs triple glazed building envelope over 50 years",
        templateId: "cradle_to_grave",
      },
      {
        id: "plinth",
        label: "Supplementary-Cementitious Concrete Plinth",
        shortTag: "Foundation Mix",
        xPct: 70,
        yPct: 78,
        stage: "A1–A3 Ready-Mix Concrete & Steel Rebar",
        scopeRole: "Scope 1 (Kiln Calcination CO2) + Scope 3 (Haulage)",
        summary:
          "Replacing ordinary Portland clinker with blast-furnace slag (CEM III) or calcined clay trims foundation carbon intensity.",
        flows: [
          { label: "CEM III low-clinker concrete (ton)", kind: "material" },
          { label: "Calcination process CO2 (kg)", kind: "emission" },
        ],
        agentPrompt: "Compare OPC concrete vs CEM III slag-blended concrete foundation",
        templateId: "cradle_to_gate",
      },
      {
        id: "forestry",
        label: "Sustainable Softwood Catchment",
        shortTag: "Forestry Source",
        xPct: 18,
        yPct: 34,
        stage: "A1 Extraction · Harvesting, Forwarding & Sawmill",
        scopeRole: "Scope 3 (Forestry Diesel) + Certified Replanting",
        summary:
          "Short regional log-haul distances to nearby CLT mills preserve timber's carbon advantage.",
        flows: [
          { label: "Harvester & logging diesel (L)", kind: "energy" },
          { label: "Biomass bark energy co-product (-MJ)", kind: "credit" },
        ],
        agentPrompt: "Analyze regional sawmill haul distance sensitivity for mass timber",
        templateId: "cradle_to_gate",
      },
    ],
  },
  {
    id: "electronics",
    name: "Clean-Tech Fab (4 Parts)",
    subtitle: "Inspect semiconductor lithography, automated optical robotics, cleanroom HVAC, and gold/copper recovery streams.",
    image: "/assets/reel-industrial.jpg",
    imageAlt: "Cleanroom multi-axis robotics inspecting silicon wafer assembly",
    defaultTemplate: "cradle_to_gate",
    hotspots: [
      {
        id: "robotics",
        label: "Precision Optical Assembly Robotics",
        shortTag: "Robotic Assembly",
        xPct: 50,
        yPct: 44,
        stage: "Gate Automation · Servo Pick-and-Place",
        scopeRole: "Scope 2 (Line Electricity per Printed Module)",
        summary:
          "High yield reduces wafer scrap rate per delivered unit, amplifying cleanroom energy efficiency.",
        flows: [
          { label: "Servo & inspection electricity (kWh)", kind: "energy" },
          { label: "Solder paste & flux traces (g)", kind: "material" },
        ],
        agentPrompt: "Build an LCA of an automated electronics assembly line",
        templateId: "cradle_to_gate",
      },
      {
        id: "wafer",
        label: "300mm Silicon Wafer & Etch Core",
        shortTag: "Silicon Wafer",
        xPct: 40,
        yPct: 62,
        stage: "Upstream Fab · Czochralski Ingot & Ion Implantation",
        scopeRole: "Scope 1 (NF3/PFC Abatement) + Scope 3 (Ultrapure Chemicals)",
        summary:
          "Point-of-use abatement burners on chamber-clean fluorinated gases determine wafer direct emissions.",
        flows: [
          { label: "Electronic-grade polysilicon (g)", kind: "material" },
          { label: "Abated PFC/NF3 trace gas (g CO2e)", kind: "emission" },
        ],
        agentPrompt: "Build a cradle-to-gate LCA of semiconductor wafer fabrication with F-gas abatement",
        templateId: "granular_urea_boundaries",
      },
      {
        id: "fab_hvac",
        label: "ISO-Class Cleanroom Airflow & Ultrapure Water",
        shortTag: "Cleanroom HVAC",
        xPct: 78,
        yPct: 24,
        stage: "Facility Base Load · 24/7 HEPA Filtration",
        scopeRole: "Scope 2 (Grid Carbon Intensity of Fab Region)",
        summary:
          "Shifting baseload fab electricity from fossil grids to contracted wind/solar PPAs radically improves chip footprint.",
        flows: [
          { label: "Base-load HVAC & UPW power (kWh)", kind: "energy" },
          { label: "Deionized rinse water loop (L)", kind: "material" },
        ],
        agentPrompt: "Compare semiconductor fab emissions across regional grid mixes",
        templateId: "renewable_vs_grid_energy",
      },
      {
        id: "precious_recovery",
        label: "Precious-Metal & Solvent Recovery Loop",
        shortTag: "Metal Recovery",
        xPct: 22,
        yPct: 74,
        stage: "End-of-Life · Gold, Palladium & Copper Refining",
        scopeRole: "Avoided Burden Credit (-kg Virgin Precious Metal)",
        summary:
          "Hydrometallurgical recovery of trace gold pins and copper planes offsets primary mining impact.",
        flows: [
          { label: "WEEE sorting energy (kWh)", kind: "energy" },
          { label: "Recovered gold & copper credit (-kg)", kind: "credit" },
        ],
        agentPrompt: "Build a closed-loop WEEE precious metal recycling LCA",
        templateId: "circular_aluminum_packaging",
      },
    ],
  },
  {
    id: "energy",
    name: "Renewables & Grid (4 Parts)",
    subtitle: "Inspect utility solar arrays, hillside wind turbines, step-up substations, and battery grid buffering.",
    image: "/assets/hero-renewable.jpg",
    imageAlt: "Solar PV farm paired with hillside wind turbines and transmission corridor",
    defaultTemplate: "renewable_vs_grid_energy",
    hotspots: [
      {
        id: "pv_modules",
        label: "Monocrystalline Solar PV Arrays",
        shortTag: "Solar PV",
        xPct: 56,
        yPct: 68,
        stage: "Cradle-to-Site · Wafer Ingot, Glass & Racking",
        scopeRole: "Amortized Scope 3 Embodied per Lifetime MWh",
        summary:
          "Silicon wafer thickness and aluminum frame recovery determine embodied impact per kWh over a 25–30 year generation life.",
        flows: [
          { label: "Polysilicon & tempered glass (kg/kWp)", kind: "material" },
          { label: "Zero-combustion operation (-kg CO2e)", kind: "credit" },
        ],
        agentPrompt: "Build a lifecycle assessment of 1 kWh generated from utility solar PV",
        templateId: "renewable_vs_grid_energy",
      },
      {
        id: "wind_turbines",
        label: "Wind Turbine Blades & Tubular Tower",
        shortTag: "Wind Turbine",
        xPct: 28,
        yPct: 32,
        stage: "Cradle + EOL · Recycled Tower Steel & Composite Blades",
        scopeRole: "Scope 3 Embodied Steel vs. 30-Year Wind Yield",
        summary:
          "High capacity factor ridge winds amortize tubular steel towers down to minimal g CO2e per kWh.",
        flows: [
          { label: "Recycled plate steel & fiberglass (kg)", kind: "material" },
          { label: "Steel scrap end-of-life credit (-kg)", kind: "credit" },
        ],
        agentPrompt: "Build an LCA of an onshore 4 MW wind turbine per kWh generated",
        templateId: "renewable_vs_grid_energy",
      },
      {
        id: "substation",
        label: "Step-Up Transformer & T&D Lines",
        shortTag: "Grid Substation",
        xPct: 78,
        yPct: 54,
        stage: "Transmission Losses · Copper Winding & SF6 Free Switchgear",
        scopeRole: "Scope 1 (SF6 Alternatives) + Line Loss Scaling",
        summary:
          "Replacing SF6 switchgear with clean-air insulation prevents potent fugitive greenhouse leaks.",
        flows: [
          { label: "Transmission voltage loss (%)", kind: "energy" },
          { label: "Switchgear dielectric gas trace", kind: "emission" },
        ],
        agentPrompt: "Analyze grid transmission losses and switchgear emissions per delivered kWh",
        templateId: "renewable_vs_grid_energy",
      },
      {
        id: "grid_bess",
        label: "Utility Battery Buffering (BESS)",
        shortTag: "Grid Storage",
        xPct: 40,
        yPct: 82,
        stage: "Storage Cycling · Round-Trip Efficiency Losses",
        scopeRole: "Scope 3 (Cell Embodied) + Peak-Shaving Displacement",
        summary:
          "Round-trip efficiency (~88%) and cycle life determine net footprint per MWh dispatched onto evening grids.",
        flows: [
          { label: "LFP stationary battery cells (kWh cap)", kind: "material" },
          { label: "Peak peaker displacement offset (-kg)", kind: "credit" },
        ],
        agentPrompt: "Evaluate grid-scale LFP battery storage per MWh discharged",
        templateId: "ev_battery_cradle_to_grave",
      },
    ],
  },
  {
    id: "materials",
    name: "Circular Lab & Alloys (4 Parts)",
    subtitle: "Inspect secondary alloy feedstock, plant fibers, wet-lab verification, and bio-material sourcing.",
    image: "/assets/canopy-lab.jpg",
    imageAlt: "Analytical glassware, recycled alloy pellets, and cellulosic botanical materials",
    defaultTemplate: "circular_aluminum_packaging",
    hotspots: [
      {
        id: "pellets",
        label: "Recycled Polymer & Metal Alloy Pellets",
        shortTag: "Recycled Pellets",
        xPct: 58,
        yPct: 68,
        stage: "Secondary Feedstock · Remelting & Compounding",
        scopeRole: "Scope 3 Avoided Primary Extractive Mining Credit",
        summary:
          "Sorted mono-material scrap re-compounding preserves polymer chains while cutting energy compared to virgin cracking.",
        flows: [
          { label: "Post-consumer regrind resin/alloy (kg)", kind: "material" },
          { label: "Virgin feedstock displaced (-kg)", kind: "credit" },
        ],
        agentPrompt: "Compare virgin vs 80% post-consumer recycled aluminum packaging",
        templateId: "circular_aluminum_packaging",
      },
      {
        id: "fibers",
        label: "Natural Cellulosic Hemp & Paper Fibers",
        shortTag: "Bio-Fibers",
        xPct: 70,
        yPct: 42,
        stage: "Biogenic Molding · Pulp Pressing & Dewatering",
        scopeRole: "Scope 2 (Press Electricity) + Biodegradable EOL",
        summary:
          "Molded cellulose fibers substitute expanded polystyrene inserts cleanly with low-temperature forming presses.",
        flows: [
          { label: "Recycled agricultural pulp (kg)", kind: "material" },
          { label: "Steam thermoforming energy (MJ)", kind: "energy" },
        ],
        agentPrompt: "Build an LCA of molded plant-fiber protective packaging",
        templateId: "circular_aluminum_packaging",
      },
      {
        id: "glassware",
        label: "Wet-Lab Elemental Assay & Provenance QA",
        shortTag: "Assay & QA",
        xPct: 33,
        yPct: 44,
        stage: "Primary Measurement · Laboratory Verification",
        scopeRole: "Primary Foreground Data vs. Secondary Pedigree Scores",
        summary:
          "Direct laboratory mass-balance measurements upgrade EcoLens Pedigree DQI scores from generic estimates to audited primary data.",
        flows: [
          { label: "Verified foreground reagent trace (g)", kind: "emission" },
          { label: "Reagent recovery solvent loop (-L)", kind: "credit" },
        ],
        agentPrompt: "Create a chemical synthesis LCA with pedigree uncertainty and balance checks",
        templateId: "granular_urea_boundaries",
      },
      {
        id: "botanical",
        label: "Forestry Bio-Extract Feedstocks",
        shortTag: "Bio-Extract",
        xPct: 83,
        yPct: 24,
        stage: "Natural Harvest · Fractionation & Solvents",
        scopeRole: "Scope 3 (Solvent Extraction vs. Water-Based Separation)",
        summary:
          "Supercritical CO2 extraction avoids petrochemical solvent air emissions during botanical active recovery.",
        flows: [
          { label: "Supercritical CO2 & electricity (kWh)", kind: "energy" },
          { label: "Residual biomass valorization (-kg)", kind: "credit" },
        ],
        agentPrompt: "Build an LCA comparing solvent vs supercritical CO2 plant extraction",
        templateId: "cradle_to_gate",
      },
    ],
  },
];

const FLOW_DOT: Record<"material" | "energy" | "emission" | "credit", string> = {
  material: "bg-[var(--material)]",
  energy: "bg-[var(--energy)]",
  emission: "bg-[var(--emission)]",
  credit: "bg-[#B7E47B]",
};

export function ProductAnatomyExplorer() {
  const reduced = Boolean(useReducedMotion());
  const [domainId, setDomainId] = useState<string>("ev");
  const domain = ANATOMY_DOMAINS.find((d) => d.id === domainId) ?? ANATOMY_DOMAINS[0];
  const [selectedSpotId, setSelectedSpotId] = useState<string>(domain.hotspots[0].id);
  const tabListRef = useRef<HTMLDivElement | null>(null);

  const selectedSpotIndex = Math.max(
    0,
    domain.hotspots.findIndex((h) => h.id === selectedSpotId),
  );
  const selectedSpot = domain.hotspots[selectedSpotIndex] ?? domain.hotspots[0];

  const handleSelectDomain = (nextId: string) => {
    const nextDomain = ANATOMY_DOMAINS.find((d) => d.id === nextId) ?? ANATOMY_DOMAINS[0];
    setDomainId(nextDomain.id);
    setSelectedSpotId(nextDomain.hotspots[0].id);
  };

  const handleDomainKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    e.preventDefault();
    const curIndex = Math.max(
      0,
      ANATOMY_DOMAINS.findIndex((d) => d.id === domain.id),
    );
    const delta = e.key === "ArrowRight" ? 1 : -1;
    const nextIdx = (curIndex + delta + ANATOMY_DOMAINS.length) % ANATOMY_DOMAINS.length;
    handleSelectDomain(ANATOMY_DOMAINS[nextIdx].id);
    const tabs = tabListRef.current?.querySelectorAll<HTMLButtonElement>('[role="tab"]');
    tabs?.[nextIdx]?.focus();
  };

  const handleNextPart = () => {
    const nextIndex = (selectedSpotIndex + 1) % domain.hotspots.length;
    setSelectedSpotId(domain.hotspots[nextIndex].id);
  };

  return (
    <section
      id="product-anatomy"
      className="bg-[var(--bg-app)] py-20 px-4 sm:px-6 text-[var(--text-primary)] border-t border-[var(--border)]"
    >
      <div className="mx-auto max-w-7xl space-y-8">
        <div className="space-y-4">
          <div className="space-y-2 max-w-2xl">
            <div className="font-mono text-xs uppercase tracking-widest text-[var(--brand)] dark:text-[#B7E47B]">
              Interactive Component Explorer · 6 Domains · 27 Parts
            </div>
            <h2 className="font-[var(--font-display)] text-3xl font-extrabold tracking-tight sm:text-4xl">
              Click any part. Inspect its lifecycle.
            </h2>
            <p className="text-sm leading-relaxed text-[var(--text-secondary)] text-pretty">
              {domain.subtitle}
            </p>
          </div>

          <div
            ref={tabListRef}
            className="flex flex-wrap gap-2"
            role="tablist"
            aria-label="Switch product domain"
            onKeyDown={handleDomainKeyDown}
          >
            {ANATOMY_DOMAINS.map((dom) => {
              const active = dom.id === domain.id;
              return (
                <button
                  key={dom.id}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  tabIndex={active ? 0 : -1}
                  onClick={() => handleSelectDomain(dom.id)}
                  className={`whitespace-nowrap rounded-full px-3.5 py-1.5 text-xs font-medium transition-[background-color,border-color,color,transform] duration-[var(--motion-fast)] active:translate-y-px cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)] ${
                    active
                      ? "bg-[var(--brand)] text-[var(--brand-contrast)] font-semibold shadow-[0_4px_14px_rgba(30,117,80,0.28)]"
                      : "border border-[var(--border)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:border-[var(--border-strong)] hover:text-[var(--text-primary)]"
                  }`}
                >
                  {dom.name}
                </button>
              );
            })}
          </div>
        </div>

        <div className="grid grid-cols-1 gap-10 lg:grid-cols-12 lg:items-center min-w-0">
          {/* Crystal-Clear Interactive Image Stage */}
          <div className="min-w-0 lg:col-span-7 space-y-3">
            <div className="relative aspect-video overflow-hidden rounded-3xl border border-[var(--border-strong)] bg-[#080B09] shadow-[var(--shadow-lg)]">
              <motion.img
                key={domain.image}
                src={domain.image}
                srcSet={`${domain.image.replace(/\.jpg$/, "-640.jpg")} 640w, ${domain.image} 1280w`}
                sizes="(max-width: 1024px) 100vw, 60vw"
                width={1280}
                height={domain.image === "/assets/canopy-lab.jpg" ? 853 : 720}
                alt={domain.imageAlt}
                initial={reduced ? false : { opacity: 0.45, scale: 1.02 }}
                animate={{ opacity: 1, scale: 1 }}
                transition={{ duration: 0.45, ease: CANOPY_EASE }}
                decoding="async"
                loading="lazy"
                className="h-full w-full object-cover object-center brightness-[1.05] contrast-[1.04]"
              />

              {domain.hotspots.map((spot, spotIdx) => {
                const isSelected = spot.id === selectedSpot.id;
                const numLabel = String(spotIdx + 1).padStart(2, "0");
                return (
                  <button
                    key={spot.id}
                    type="button"
                    aria-pressed={isSelected}
                    aria-label={`Inspect ${spot.label}`}
                    onClick={() => setSelectedSpotId(spot.id)}
                    style={{ left: `${spot.xPct}%`, top: `${spot.yPct}%` }}
                    className="anatomy-pin group absolute -translate-x-1/2 -translate-y-1/2 cursor-pointer rounded-full focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]"
                  >
                    {/* Compact numbered dot on mobile (< sm) so the cutaway photo stays clean */}
                    <span
                      className={`sm:hidden relative flex h-7 w-7 items-center justify-center rounded-full border font-mono text-[10px] font-bold shadow-md transition-[transform,border-color,background-color] duration-150 ${
                        isSelected
                          ? "border-[#B7E47B] bg-[#1E7550] text-[#F3F5EF] scale-110 shadow-[0_0_16px_rgba(183,228,123,0.55)]"
                          : "border-white/50 bg-[#080B09]/85 text-[#F3F5EF]"
                      }`}
                    >
                      {numLabel}
                    </span>

                    {/* Full labeled pill on sm+ */}
                    <span
                      className={`hidden sm:flex relative items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-semibold shadow-lg transition-[transform,border-color,background-color,box-shadow] duration-150 ${
                        isSelected
                          ? "border-[#B7E47B] bg-[#1E7550] text-[#F3F5EF] shadow-[0_0_24px_rgba(183,228,123,0.55)] scale-105"
                          : "border-white/35 bg-black/82 text-[#F3F5EF] hover:border-[#B7E47B]"
                      }`}
                    >
                      <span className="h-1.5 w-1.5 rounded-full bg-[#B7E47B]" />
                      <span className="whitespace-nowrap">{spot.shortTag}</span>
                    </span>
                  </button>
                );
              })}
            </div>

            {/* Mobile-only labeled part picker chips below the photo */}
            <div
              className="flex sm:hidden w-full max-w-full min-w-0 gap-1.5 overflow-x-auto pb-1"
              aria-label="Select component part"
            >
              {domain.hotspots.map((spot, spotIdx) => {
                const isSelected = spot.id === selectedSpot.id;
                return (
                  <button
                    key={`chip-${spot.id}`}
                    type="button"
                    aria-pressed={isSelected}
                    onClick={() => setSelectedSpotId(spot.id)}
                    className={`anatomy-pin inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border px-3 py-2 text-xs font-medium transition-[background-color,border-color,color] duration-150 cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)] ${
                      isSelected
                        ? "border-[var(--brand)] bg-[var(--brand)] text-[var(--brand-contrast)] font-semibold"
                        : "border-[var(--border)] bg-[var(--bg-surface)] text-[var(--text-secondary)]"
                    }`}
                  >
                    <span className="font-mono text-[10px] opacity-80">
                      {String(spotIdx + 1).padStart(2, "0")}
                    </span>
                    <span>{spot.shortTag}</span>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Theme-Aware Clean Component Inspector */}
          <motion.div
            key={selectedSpot.id}
            initial={reduced ? false : { opacity: 0, x: 8 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ duration: 0.25, ease: CANOPY_EASE }}
            className="min-w-0 lg:col-span-5 space-y-5"
          >
            <div className="space-y-2 min-w-0">
              <div className="flex items-start sm:items-center justify-between gap-2 min-w-0">
                <div className="min-w-0 font-mono text-[11px] uppercase tracking-wider text-[var(--brand)] dark:text-[#B7E47B]">
                  {selectedSpot.stage}
                </div>
                <span className="shrink-0 rounded-full border border-[var(--border)] bg-[var(--bg-surface)] px-2 py-0.5 font-mono text-[11px] text-[var(--text-secondary)]">
                  Part {String(selectedSpotIndex + 1).padStart(2, "0")} / {String(domain.hotspots.length).padStart(2, "0")}
                </span>
              </div>
              <h3 className="font-[var(--font-display)] text-2xl sm:text-3xl font-extrabold leading-tight">
                {selectedSpot.label}
              </h3>
              <p className="text-sm leading-relaxed text-[var(--text-secondary)]">
                {selectedSpot.summary}
              </p>
            </div>

            <div className="border-t border-[var(--border)] pt-4 space-y-1">
              <div className="font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                Boundary &amp; Scope Role
              </div>
              <div className="text-xs font-medium text-[var(--text-primary)]">{selectedSpot.scopeRole}</div>
            </div>

            <div className="border-t border-[var(--border)] pt-4 space-y-2.5">
              <div className="font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                Mapped Canvas Flows
              </div>
              <ul className="space-y-1.5 text-xs text-[var(--text-secondary)] list-none p-0 m-0">
                {selectedSpot.flows.map((f) => (
                  <li key={f.label} className="flex items-center gap-2">
                    <span className={`h-2 w-2 shrink-0 rounded-full ${FLOW_DOT[f.kind]}`} />
                    <span>{f.label}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="flex flex-wrap gap-2.5 pt-3">
              <a href={`/app.html?agent=1&prompt=${encodeURIComponent(selectedSpot.agentPrompt)}`}>
                <Button variant="lime" size="md">
                  <Bot className="h-4 w-4" />
                  <span>Draft with LCA Agent</span>
                </Button>
              </a>
              <a href={`/app.html?template=${encodeURIComponent(selectedSpot.templateId)}`}>
                <Button variant="secondary" size="md">
                  <Layers className="h-4 w-4 text-[var(--brand)] dark:text-[#B7E47B]" />
                  <span>Open Model</span>
                  <ArrowRight className="h-3.5 w-3.5" />
                </Button>
              </a>
              <Button
                variant="ghost"
                size="md"
                onClick={handleNextPart}
                aria-label="Inspect next part"
              >
                <span>Next part</span>
                <ArrowRight className="h-3.5 w-3.5" />
              </Button>
            </div>
          </motion.div>
        </div>
      </div>
    </section>
  );
}
