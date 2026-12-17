import { Compass, Minimize2 } from "lucide-react";
import { type PointerEvent as ReactPointerEvent, useLayoutEffect, useRef, useState } from "react";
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
  source: "#34d399",
  process: "#1e7550",
  transport: "#fbbf24",
  product: "#60a5fa",
  environment: "#fb7185",
  waste: "#a7f3d0",
};

const SVG_W = 180;
const SVG_H = 108;

export function CanvasHud() {
  const [state, setState] = useState<CanvasHudSyncPayload | null>(null);
  const [collapsed, setCollapsed] = useState(false);
  const draggingRef = useRef(false);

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

  if (!state || state.viewMode === "results" || !state.nodes.length) {
    return null;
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
      <div className="pointer-events-auto absolute right-3.5 bottom-3.5 z-[9] hidden sm:block">
        <button
          type="button"
          onClick={() => setCollapsed(false)}
          className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-strong)] bg-[var(--bg-surface)]/95 px-3 py-1.5 text-[11px] font-semibold text-[var(--text-primary)] shadow-lg backdrop-blur-md hover:border-[var(--accent)] cursor-pointer"
          title="Open Canopy Canvas Minimap"
        >
          <Compass className="h-3.5 w-3.5 text-[var(--accent)]" />
          <span>Map ({nonBoundaryNodes.length})</span>
        </button>
      </div>
    );
  }

  return (
    <div className="pointer-events-auto absolute right-3.5 bottom-3.5 z-[9] hidden w-[198px] overflow-hidden rounded-xl border border-[var(--border-strong)] bg-[var(--bg-surface)]/92 p-2 shadow-xl backdrop-blur-md sm:block">
      <div className="mb-1.5 flex items-center justify-between px-1 text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
        <span className="inline-flex items-center gap-1 text-[var(--text-secondary)]">
          <Compass className="h-3 w-3 text-[var(--accent)]" />
          Canopy Map
        </span>
        <div className="flex items-center gap-1.5">
          <span className="mono">{nonBoundaryNodes.length}n · {state.edges.length}e</span>
          <button
            type="button"
            onClick={() => setCollapsed(true)}
            className="rounded p-0.5 text-[var(--text-muted)] hover:bg-[var(--brand-soft)] hover:text-[var(--text-primary)] cursor-pointer"
            title="Minimize minimap"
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
            fill="rgba(30, 117, 80, 0.08)"
            stroke="rgba(183, 228, 123, 0.35)"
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
              stroke="rgba(180, 194, 186, 0.35)"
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
              fill={NODE_COLORS[n.type] || "#94a3b8"}
              stroke={isSel ? "#b7e47b" : "none"}
              strokeWidth={isSel ? 1.5 : 0}
              opacity={0.92}
            />
          );
        })}

        {/* Active Viewport Lens */}
        <rect
          x={camX * fitScale + offsetX}
          y={camY * fitScale + offsetY}
          width={Math.max(8, camW * fitScale)}
          height={Math.max(8, camH * fitScale)}
          rx={2}
          fill="rgba(183, 228, 123, 0.08)"
          stroke="#b7e47b"
          strokeWidth={1.1}
        />
      </svg>
    </div>
  );
}
