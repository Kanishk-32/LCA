import { createBlankDiagram } from "./state.js?v=20261206";

export const OFFLINE_STRUCTURAL_STEPS = [
  { id: "raw_material_supply", name: "Raw material / feedstock", node_type: "source", default_unit: "kg", category: "1. Inputs & Energy", default_stage: "cradle", description: "Generic upstream material input" },
  { id: "component_supply", name: "Sub-component / part", node_type: "source", default_unit: "item", category: "1. Inputs & Energy", default_stage: "cradle", description: "Purchased component or module" },
  { id: "electricity_grid", name: "Grid electricity", node_type: "source", default_unit: "kWh", category: "1. Inputs & Energy", default_stage: "cradle", description: "Grid electricity supply" },
  { id: "thermal_heat_supply", name: "Thermal heat / steam", node_type: "source", default_unit: "MJ", category: "1. Inputs & Energy", default_stage: "cradle", description: "Process heat or steam supply" },
  { id: "water_supply", name: "Water supply", node_type: "source", default_unit: "L", category: "1. Inputs & Energy", default_stage: "cradle", description: "Municipal or process water" },
  { id: "road_transport", name: "Road / truck freight", node_type: "transport", default_unit: "tkm", category: "2. Transport & Logistics", default_stage: "gate", description: "Freight transport step" },
  { id: "sea_transport", name: "Sea / ocean shipping", node_type: "transport", default_unit: "tkm", category: "2. Transport & Logistics", default_stage: "gate", description: "Marine cargo shipping" },
  { id: "manufacturing_step", name: "Core production / conversion", node_type: "process", default_unit: "kg", category: "3. Core Operations", default_stage: "gate", description: "Primary processing step" },
  { id: "service_operation", name: "Service / digital operation", node_type: "process", default_unit: "item", category: "3. Core Operations", default_stage: "gate", description: "Operational service step" },
  { id: "use_phase", name: "Customer use phase", node_type: "process", default_unit: "kg", category: "4. Use & End-of-Life", default_stage: "use", description: "Product use stage" },
  { id: "recycling_loop", name: "Reuse / recycling recovery", node_type: "process", default_unit: "kg", category: "4. Use & End-of-Life", default_stage: "grave", description: "Recovery or recycling loop" },
  { id: "grave_disposal", name: "End-of-life treatment", node_type: "process", default_unit: "kg", category: "4. Use & End-of-Life", default_stage: "grave", description: "End-of-life disposal stage" },
  { id: "final_product", name: "Delivered product / service (FU)", node_type: "product", default_unit: "kg", category: "5. Outputs & Boundaries", default_stage: "gate", description: "Functional unit output" },
  { id: "environment", name: "Environment (emissions sink)", node_type: "environment", default_unit: "kg", category: "5. Outputs & Boundaries", default_stage: "gate", description: "Air/water/soil sink" },
  { id: "waste_sink", name: "Waste / effluent sink", node_type: "waste", default_unit: "kg", category: "5. Outputs & Boundaries", default_stage: "grave", description: "Receiving waste sink" },
  { id: "system_boundary", name: "System boundary frame", node_type: "boundary", default_unit: "kg", category: "5. Outputs & Boundaries", default_stage: "gate", description: "Group foreground vs background" },
];

export const OFFLINE_STRUCTURAL_FLOWS = [
  { id: "raw_material", name: "Raw material / feedstock", kind: "material", default_unit: "kg" },
  { id: "intermediate_material", name: "Intermediate output", kind: "material", default_unit: "kg" },
  { id: "finished_product", name: "Delivered product / output", kind: "material", default_unit: "kg" },
  { id: "electricity_grid", name: "Electricity (grid)", kind: "energy", default_unit: "kWh" },
  { id: "thermal_energy", name: "Thermal heat / energy", kind: "energy", default_unit: "MJ" },
  { id: "freight_transport", name: "Freight transport", kind: "material", default_unit: "tkm" },
  { id: "co2_fossil", name: "CO2 (to air)", kind: "emission", default_unit: "kg" },
  { id: "solid_waste", name: "Solid process waste", kind: "material", default_unit: "kg" },
];

export const OFFLINE_UNITS = [
  { symbol: "kg", name: "Kilogram" },
  { symbol: "t", name: "Tonne" },
  { symbol: "kWh", name: "Kilowatt-hour" },
  { symbol: "MJ", name: "Megajoule" },
  { symbol: "tkm", name: "Tonne-km" },
  { symbol: "item", name: "Item / unit" },
];

export function buildOfflineLibrary() {
  return {
    processes: OFFLINE_STRUCTURAL_STEPS,
    flows: OFFLINE_STRUCTURAL_FLOWS,
    units: OFFLINE_UNITS,
    methods: [],
    scopes: [],
    gridRegions: [],
    blueprints: [],
    templates: [],
  };
}

export function createInitialPlaceholderDiagram() {
  // Start from an empty scaffold; replaced by the real cradle-to-gate blueprint once the API loads.
  return createBlankDiagram("gwp100_ar6", "kg");
}
