import { Compass, Minimize2 } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { type PointerEvent as ReactPointerEvent, useEffect, useLayoutEffect, useRef, useState } from "react";
import type { ProjectEdge, ProjectNode } from "../../api/types";

export interface CanvasHudSyncPayload {
  nodes: ProjectNode[];
  edges: ProjectEdge[];
  selection?: { type?: string | null; id?: string | number | null };
  viewMode: string;
  scale: number;
  panX: number;
  panY: number;
  viewportWidth: number;
  viewportHeight: number;
  nodeWidth: number;
  nodeHeight: number;
}

export interface CanvasBridge {
  panToWorld: (wx: number, wy: number) => void;
  fit: () => void;
  zoomIn: () => void;
  zoomOut: () => void;
}

declare global {
  interface Window {
    __ECOLENS_CANVAS_BRIDGE__?: CanvasBridge;
    __ECOLENS_CANVAS_HUD_CTRL__?: {
      sync: (payload: CanvasHudSyncPayload) => void;
    };
  }
}

const NODE_COLORS: Record<string, string> = {
  source: "var(--ring-input)",
  process: "var(--brand)",
  transport: "var(--flow-energy)",
  product: "var(--ring-output)",
  environment: "var(--flow-emission)",
  waste: "var(--ring-waste)",
};

const COLLAPSE_KEY = "ecolens_minimap_collapsed_v1";
const CANOPY_EASE: [number, number, number, number] = [0.22, 1, 0.36, 1];

const SVG_W = 200;
const SVG_H = 108;

function readCollapsed(): boolean {
  try {
    return window.localStorage.getItem(COLLAPSE_KEY) === "1";
  } catch {
    return false;
  }
}

function focusLibrary() {
  document.getElementById("workspace-grid")?.classList.remove("hide-left");
  const search = document.getElementById("library-search");
  if (search instanceof HTMLElement) {
    search.focus();
    search.scrollIntoView({ block: "nearest" });
  }
}

export function CanvasHud() {
  const [state, setState] = useState<CanvasHudSyncPayload | null>(null);
  const [collapsed, setCollapsed] = useState(readCollapsed);
  const draggingRef = useRef(false);
  const reduced = Boolean(useReducedMotion());

  useLayoutEffect(() => {
    window.__ECOLENS_CANVAS_HUD_CTRL__ = {
      sync(payload: CanvasHudSyncPayload) {
        setState(payload);
      },
    };
    const pending = (window as unknown as { __ECOLENS_PENDING_CANVAS_HUD__?: CanvasHudSyncPayload })
      .__ECOLENS_PENDING_CANVAS_HUD__;
    if (pending) {
      delete (window as unknown as { __ECOLENS_PENDING_CANVAS_HUD__?: unknown })
        .__ECOLENS_PENDING_CANVAS_HUD__;
      setState(pending);
    }
    return () => {
      delete window.__ECOLENS_CANVAS_HUD_CTRL__;
    };
  }, []);

  useEffect(() => {
    try {
      window.localStorage.setItem(COLLAPSE_KEY, collapsed ? "1" : "0");
    } catch {
      // Ignore storage access restriction.
    }
  }, [collapsed]);

  if (!state || state.viewMode === "results") {
    return null;
  }

  if (!state.nodes.length) {
    return (
      <div className="canvas-onboarding no-print" role="region" aria-label="Getting started">
        <div className="canvas-onboarding-card">
          <h2 className="canvas-onboarding-title">Start your first lifecycle model</h2>
          <p className="canvas-onboarding-copy">
            Add a step, connect its flows, then calculate. You can also begin from a ready-made
            structure or let the LCA Agent draft a model with you.
          </p>
          <div className="canvas-onboarding-actions">
            <button
              type="button"
              className="canvas-onboarding-action"
              onClick={() => document.getElementById("menu-blueprints")?.click()}
            >
              <span className="canvas-onboarding-action-label">Load a starting structure</span>
              <span className="canvas-onboarding-action-hint">Cradle, gate, circular or service scaffold</span>
            </button>
            <button
              type="button"
              className="canvas-onboarding-action"
              onClick={focusLibrary}
            >
              <span className="canvas-onboarding-action-label">Drag a process from the Library</span>
              <span className="canvas-onboarding-action-hint">Search processes and drop them here</span>
            </button>
            <button
              type="button"
              className="canvas-onboarding-action"
              onClick={() => document.getElementById("btn-agent-toggle")?.click()}
            >
              <span className="canvas-onboarding-action-label">Ask the LCA Agent</span>
              <span className="canvas-onboarding-action-hint">Describe a product and get a draft</span>
            </button>
          </div>
          <div className="canvas-steps-strip" aria-label="Three steps to a result">
            <span className="canvas-step">
              <span className="canvas-step-index">1</span>
              Add steps
            </span>
            <span className="canvas-step-sep" aria-hidden="true">→</span>
            <span className="canvas-step">
              <span className="canvas-step-index">2</span>
              Connect flows
            </span>
            <span className="canvas-step-sep" aria-hidden="true">→</span>
            <span className="canvas-step">
              <span className="canvas-step-index">3</span>
              Calculate
            </span>
          </div>
        </div>
      </div>
    );
  }

  const nw = state.nodeWidth || 186;
  const nh = state.nodeHeight || 76;
  const minX = Math.min(...state.nodes.map((n) => n.x)) - 60;
  const minY = Math.min(...state.nodes.map((n) => n.y)) - 60;
  const maxX =
    Math.max(
      ...state.nodes.map((n) => n.x + (n.type === "boundary" ? n.width || 420 : nw)),
    ) + 60;
  const maxY =
    Math.max(
      ...state.nodes.map((n) => n.y + (n.type === "boundary" ? n.height || 260 : nh)),
    ) + 60;

  const worldW = Math.max(400, maxX - minX);
  const worldH = Math.max(260, maxY - minY);
  const fitScale = Math.min(SVG_W / worldW, SVG_H / worldH);
  const offsetX = (SVG_W - worldW * fitScale) / 2 - minX * fitScale;
  const offsetY = (SVG_H - worldH * fitScale) / 2 - minY * fitScale;

  const camX = -state.panX / state.scale;
  const camY = -state.panY / state.scale;
  const camW = state.viewportWidth / state.scale;
  const camH = state.viewportHeight / state.scale;

  const nodesById = new Map(state.nodes.map((n) => [n.id, n]));
  const nonBoundaryNodes = state.nodes.filter((n) => n.type !== "boundary");
  const boundaryNodes = state.nodes.filter((n) => n.type === "boundary");

  const panAtEvent = (e: ReactPointerEvent<SVGSVGElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const px = e.clientX - rect.left;
    const py = e.clientY - rect.top;
    const wx = (px - offsetX) / fitScale;
    const wy = (py - offsetY) / fitScale;
    window.__ECOLENS_CANVAS_BRIDGE__?.panToWorld(wx, wy);
  };

  if (collapsed) {
    return (
      <div className="pointer-events-auto absolute right-3.5 bottom-3 z-[9] max-sm:hidden">
        <button
          type="button"
          onClick={() => setCollapsed(false)}
          className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-strong)] bg-[var(--bg-surface)]/95 px-3 py-1.5 text-[11px] font-semibold text-[var(--text-primary)] shadow-lg backdrop-blur-md hover:border-[var(--accent)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)] cursor-pointer"
          title="Open Canopy Canvas Minimap"
        >
          <Compass className="h-3.5 w-3.5 text-[var(--accent)]" />
          <span>Map ({nonBoundaryNodes.length})</span>
        </button>
      </div>
    );
  }

  return (
    <div className="pointer-events-auto absolute right-3.5 bottom-3 z-[9] w-[218px] max-sm:hidden overflow-hidden rounded-xl border border-[var(--border-strong)] bg-[var(--bg-surface)]/92 p-2 shadow-xl backdrop-blur-md">
      <div className="mb-1.5 flex items-center justify-between gap-1 px-1 text-[9px] font-semibold uppercase tracking-wide text-[var(--text-muted)]">
        <span className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap text-[var(--text-secondary)]">
          <Compass className="h-3 w-3 shrink-0 text-[var(--accent)]" />
          Canopy Map
        </span>
        <div className="flex items-center gap-1 whitespace-nowrap">
          <span className="mono text-[9px] font-semibold text-[var(--text-secondary)]" title="Canvas zoom">
            {Math.round(state.scale * 100)}%
          </span>
          <span className="mono">{nonBoundaryNodes.length}n · {state.edges.length}e</span>
          <button
            type="button"
            onClick={() => setCollapsed(true)}
            className="rounded p-0.5 text-[var(--text-muted)] hover:bg-[var(--brand-soft)] hover:text-[var(--text-primary)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)] cursor-pointer"
            title="Minimize minimap"
            aria-label="Minimize minimap"
          >
            <Minimize2 className="h-3 w-3" />
          </button>
        </div>
      </div>

      <svg
        width={SVG_W}
        height={SVG_H}
        viewBox={`0 0 ${SVG_W} ${SVG_H}`}
        className="block rounded-lg border border-[var(--border)] bg-[var(--bg-app)] cursor-crosshair"
        onPointerDown={(e) => {
          draggingRef.current = true;
          e.currentTarget.setPointerCapture(e.pointerId);
          panAtEvent(e);
        }}
        onPointerMove={(e) => {
          if (draggingRef.current) panAtEvent(e);
        }}
        onPointerUp={(e) => {
          draggingRef.current = false;
          if (e.currentTarget.hasPointerCapture(e.pointerId)) {
            e.currentTarget.releasePointerCapture(e.pointerId);
          }
        }}
      >
        {/* Boundaries */}
        {boundaryNodes.map((b) => (
          <rect
            key={b.id}
            x={b.x * fitScale + offsetX}
            y={b.y * fitScale + offsetY}
            width={(b.width || 420) * fitScale}
            height={(b.height || 260) * fitScale}
            rx={3}
            style={{ fill: "var(--boundary-fg-bg)", stroke: "var(--boundary-fg)" }}
            strokeDasharray="3 2"
            strokeWidth={0.8}
          />
        ))}

        {/* Edges */}
        {state.edges.map((edge, idx) => {
          const s = nodesById.get(edge.from);
          const d = nodesById.get(edge.to);
          if (!s || !d) return null;
          return (
            <line
              key={`${edge.from}-${edge.to}-${idx}`}
              x1={(s.x + nw / 2) * fitScale + offsetX}
              y1={(s.y + nh / 2) * fitScale + offsetY}
              x2={(d.x + nw / 2) * fitScale + offsetX}
              y2={(d.y + nh / 2) * fitScale + offsetY}
              style={{ stroke: "var(--text-secondary)", opacity: 0.35 }}
              strokeWidth={0.9}
            />
          );
        })}

        {/* Non-boundary nodes */}
        {nonBoundaryNodes.map((n) => {
          const isSel = state.selection?.type === "node" && state.selection?.id === n.id;
          return (
            <rect
              key={n.id}
              x={n.x * fitScale + offsetX}
              y={n.y * fitScale + offsetY}
              width={Math.max(4, nw * fitScale)}
              height={Math.max(3, nh * fitScale)}
              rx={1.5}
              style={{
                fill: NODE_COLORS[n.type] || "var(--text-muted)",
                stroke: isSel ? "var(--accent)" : "none",
              }}
              strokeWidth={isSel ? 1.5 : 0}
              opacity={0.92}
            />
          );
        })}

        {/* Active Viewport Lens — smooth tween between syncs */}
        <motion.rect
          initial={false}
          animate={{
            x: camX * fitScale + offsetX,
            y: camY * fitScale + offsetY,
            width: Math.max(8, camW * fitScale),
            height: Math.max(8, camH * fitScale),
          }}
          transition={{ duration: reduced ? 0 : 0.16, ease: CANOPY_EASE }}
          rx={2}
          style={{ fill: "var(--brand-soft)", stroke: "var(--accent)" }}
          strokeWidth={1.1}
        />
      </svg>
    </div>
  );
}
