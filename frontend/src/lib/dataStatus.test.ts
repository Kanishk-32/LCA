import { describe, expect, it } from "vitest";

import type { ProjectDiagram } from "../api/types";
import {
  dataStatusInfo,
  diagramScreeningSummary,
  edgeDataStatusInfo,
  projectDataStatusInfo,
} from "./dataStatus";

describe("dataStatusInfo", () => {
  it("treats published and literature values as defensible", () => {
    for (const raw of ["published", "literature", "Literature"]) {
      const info = dataStatusInfo(raw);
      expect(info?.screening).toBe(false);
    }
  });

  it("marks assumptions and placeholders as screening-grade", () => {
    expect(dataStatusInfo("assumption")).toMatchObject({ label: "Screening-grade", screening: true });
    expect(dataStatusInfo("placeholder")).toMatchObject({ label: "Screening-grade", screening: true });
    expect(dataStatusInfo("synthetic")?.screening).toBe(true);
  });

  it("returns null for an absent status and 'Unstated' for an unknown one", () => {
    expect(dataStatusInfo(null)).toBeNull();
    expect(dataStatusInfo("")).toBeNull();
    expect(dataStatusInfo("made-up")).toMatchObject({ label: "Unstated", screening: true });
  });

  it("reads a screening hint out of the source text when no status is declared", () => {
    const info = dataStatusInfo(null, "P runoff 1.5% placeholder x stoichiometry");
    expect(info).toMatchObject({ label: "Screening-grade", screening: true });
  });

  it("does not flag an ordinary source string", () => {
    expect(dataStatusInfo(null, "Utility bill, 2025")).toBeNull();
  });
});

describe("edgeDataStatusInfo", () => {
  it("prefers data_type over the source text", () => {
    const info = edgeDataStatusInfo({
      id: "e1",
      from: "a",
      to: "b",
      flow: "electricity_grid",
      kind: "energy",
      amount: 1,
      unit: "kWh",
      data_type: "measured",
      source: "placeholder until metered",
    });
    expect(info?.label).toBe("Measured");
    expect(info?.screening).toBe(false);
  });

  it("falls back to the source text", () => {
    const info = edgeDataStatusInfo({
      id: "e2",
      from: "a",
      to: "b",
      flow: "n2o",
      kind: "emission",
      amount: 1,
      unit: "kg",
      source: "Hypothetical value pending measurement",
    });
    expect(info?.screening).toBe(true);
  });

  it("returns null when an edge says nothing", () => {
    expect(
      edgeDataStatusInfo({
        id: "e3",
        from: "a",
        to: "b",
        flow: "n2o",
        kind: "emission",
        amount: 1,
        unit: "kg",
      }),
    ).toBeNull();
  });
});

describe("diagramScreeningSummary", () => {
  const diagram = {
    project: {
      name: "NPK",
      scope: "cradle_to_grave",
      method: "gwp100_ar6",
      functional_unit: { node: "product", amount: 1, unit: "t" },
      data_status: "derived",
    },
    nodes: [],
    edges: [
      {
        id: "e1",
        from: "a",
        to: "b",
        flow: "dap_fertilizer",
        kind: "material",
        amount: 326,
        unit: "kg",
        data_type: "calculated",
      },
      {
        id: "e2",
        from: "a",
        to: "b",
        flow: "phosphate_water",
        kind: "emission",
        amount: 3,
        unit: "kg",
        source: "1.5% placeholder runoff fraction",
      },
      {
        id: "e3",
        from: "a",
        to: "b",
        flow: "n2o",
        kind: "emission",
        amount: 3.3,
        unit: "kg",
        data_type: "assumption",
      },
    ],
  } as unknown as ProjectDiagram;

  it("counts only the exchanges that rest on an assumption", () => {
    const summary = diagramScreeningSummary(diagram);
    expect(summary.total).toBe(3);
    expect(summary.screening).toBe(2);
    expect(summary.share).toBeCloseTo(2 / 3, 6);
    expect(summary.flows).toEqual(["phosphate_water", "n2o"]);
  });

  it("handles an empty or absent diagram", () => {
    expect(diagramScreeningSummary(null)).toMatchObject({ screening: 0, total: 0, share: 0 });
  });

  it("reports the project-level status", () => {
    expect(projectDataStatusInfo(diagram)?.label).toBe("Derived");
    expect(projectDataStatusInfo(null)).toBeNull();
  });
});
