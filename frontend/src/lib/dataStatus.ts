/**
 * Data-status labels and the "screening-grade" rule.
 *
 * Every number in a diagram is supposed to say where it came from. Templates and
 * playbooks carry a `data_status` (`published`, `derived`, `literature`,
 * `assumption`, `placeholder`), and an edge can carry a `data_type`
 * (`measured`, `calculated`, `estimated`, `generic`) plus a free-text source.
 * This module turns any of that into one label, one tone, and a flag saying
 * whether the number is screening-grade rather than a defensible figure.
 */

import type { ProjectDiagram, ProjectEdge } from "../api/types";

export type DataStatusTone = "emerald" | "lime" | "amber" | "coral" | "blue" | "neutral";

export interface DataStatusInfo {
  /** Short label ("Assumption", "Screening-grade", ...). */
  label: string;
  tone: DataStatusTone;
  /** True when the value must be read as an order-of-magnitude screening figure. */
  screening: boolean;
  /** One line explaining why, for a tooltip. */
  detail: string;
}

const STATUS: Record<string, DataStatusInfo> = {
  published: {
    label: "Published",
    tone: "emerald",
    screening: false,
    detail: "Taken from a published, citable source.",
  },
  literature: {
    label: "Literature",
    tone: "emerald",
    screening: false,
    detail: "Taken from peer-reviewed or official literature.",
  },
  measured: {
    label: "Measured",
    tone: "emerald",
    screening: false,
    detail: "Measured on site or metered.",
  },
  calculated: {
    label: "Calculated",
    tone: "blue",
    screening: false,
    detail: "Computed from other values in this project.",
  },
  derived: {
    label: "Derived",
    tone: "blue",
    screening: false,
    detail: "Derived by a documented mass or energy balance.",
  },
  estimated: {
    label: "Estimated",
    tone: "amber",
    screening: false,
    detail: "Estimated from a related process; wider uncertainty than measured data.",
  },
  generic: {
    label: "Generic DB",
    tone: "lime",
    screening: false,
    detail: "Background process from an LCI database.",
  },
  assumption: {
    label: "Screening-grade",
    tone: "amber",
    screening: true,
    detail: "An assumption: usable to compare options, not for a certified claim.",
  },
  placeholder: {
    label: "Screening-grade",
    tone: "coral",
    screening: true,
    detail: "A placeholder value awaiting a cited source: screening use only.",
  },
  synthetic: {
    label: "Synthetic",
    tone: "coral",
    screening: true,
    detail: "Synthetic test data, not a real process.",
  },
  structural: {
    label: "Structure only",
    tone: "neutral",
    screening: true,
    detail: "A starting structure without data.",
  },
  unknown: {
    label: "Unstated",
    tone: "neutral",
    screening: true,
    detail: "No data status declared.",
  },
};

const SCREENING_SOURCE_HINTS = ["placeholder", "assumption", "illustrative", "hypothetical", "todo"];

/** Map one status or data-type string onto its label, tone and screening flag. */
export function dataStatusInfo(raw?: string | null, source?: string | null): DataStatusInfo | null {
  const key = String(raw || "").trim().toLowerCase();
  if (key && STATUS[key]) return STATUS[key];
  const sourceText = String(source || "").toLowerCase();
  if (sourceText && SCREENING_SOURCE_HINTS.some((hint) => sourceText.includes(hint))) {
    return {
      label: "Screening-grade",
      tone: key ? "coral" : "amber",
      screening: true,
      detail: "The source text marks this value as a placeholder or assumption.",
    };
  }
  if (!key) return null;
  return STATUS.unknown;
}

/** Data status for a project, preferring the declared project status. */
export function projectDataStatusInfo(diagram?: ProjectDiagram | null): DataStatusInfo | null {
  const project = diagram?.project as { data_status?: string | null } | undefined;
  return dataStatusInfo(project?.data_status, null);
}

/** Edge-level status, from `data_type` first and the source text second. */
export function edgeDataStatusInfo(edge?: ProjectEdge | null): DataStatusInfo | null {
  if (!edge) return null;
  const typed = dataStatusInfo(edge.data_type, edge.source);
  if (typed) return typed;
  return dataStatusInfo(null, edge.source);
}

/**
 * Summarise how much of a diagram is screening-grade.
 *
 * `screening` counts exchanges whose value is an assumption, a placeholder, or
 * otherwise flagged in its source text; `total` is the number of exchanges.
 */
export function diagramScreeningSummary(diagram?: ProjectDiagram | null): {
  screening: number;
  total: number;
  share: number;
  flows: string[];
} {
  const edges = diagram?.edges || [];
  const flows: string[] = [];
  let screening = 0;
  for (const edge of edges) {
    const info = edgeDataStatusInfo(edge);
    if (info?.screening) {
      screening += 1;
      if (!flows.includes(edge.flow)) flows.push(edge.flow);
    }
  }
  return {
    screening,
    total: edges.length,
    share: edges.length ? screening / edges.length : 0,
    flows,
  };
}
