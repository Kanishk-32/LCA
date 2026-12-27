import { ArrowRight, Eye, Layers, Search } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { useEffect, useMemo, useState } from "react";
import { requestJson } from "../../api/client";
import type { ProjectDiagram } from "../../api/types";
import { PageHero } from "../../components/site/PageHero";
import { SiteFooter } from "../../components/site/SiteFooter";
import { revealProps } from "../../components/site/motion";
import { Badge, Button, Card, Modal } from "../../design-system";

interface BlueprintItem {
  id: string;
  name: string;
  description?: string;
  data_status?: string;
  diagram: ProjectDiagram;
}

type StructureFilter = "all" | "boundary" | "circular" | "operations";

function structureGroup(bp: BlueprintItem): Exclude<StructureFilter, "all"> {
  const txt = `${bp.id} ${bp.name} ${bp.description || ""}`.toLowerCase();
  if (txt.includes("circular") || txt.includes("recycl") || txt.includes("reuse")) return "circular";
  if (txt.includes("gate") || txt.includes("operat") || txt.includes("supply")) return "operations";
  return "boundary";
}

export function StructuresPage() {
  const reduced = Boolean(useReducedMotion());
  const [blueprints, setBlueprints] = useState<BlueprintItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<StructureFilter>("all");
  const [query, setQuery] = useState("");
  const [previewBp, setPreviewBp] = useState<BlueprintItem | null>(null);

  useEffect(() => {
    let cancelled = false;
    requestJson<BlueprintItem[]>("/api/blueprints")
      .then((res) => {
        if (!cancelled) setBlueprints(res || []);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Failed to load structures");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    return blueprints.filter((bp) => {
      if (filter !== "all" && structureGroup(bp) !== filter) return false;
      if (!q) return true;
      return `${bp.id} ${bp.name} ${bp.description || ""}`.toLowerCase().includes(q);
    });
  }, [blueprints, filter, query]);

  return (
    <div className="min-h-[100svh] bg-[var(--bg-app)] text-[var(--text-primary)] font-[var(--font-sans)] overflow-x-clip">
      <PageHero
        active="resources"
        eyebrow="Starting Structures"
        title="Clean architectural scaffolds ready for your flows."
        description="Start from an empty structural skeleton tailored to your boundary definition—cradle-to-gate, gate-to-gate, circular reuse, or multi-stage operations—or launch a completely blank canvas."
        imageSrc="/assets/canopy-lab.jpg"
        imageAlt="Structured engineering diagram workspace"
        actions={
          <a href="/app.html">
            <Button variant="lime" size="lg">
              <Layers className="h-4 w-4" />
              <span>Open Blank Canvas</span>
            </Button>
          </a>
        }
      />

      <section className="mx-auto max-w-7xl px-4 py-16 sm:px-6 sm:py-20">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex flex-wrap gap-2">
            {(
              [
                { id: "all", label: "All Structures" },
                { id: "boundary", label: "Core Boundaries" },
                { id: "operations", label: "Plant & Operations" },
                { id: "circular", label: "Circular & Recovery" },
              ] as const
            ).map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setFilter(tab.id)}
                className={`rounded-full px-3.5 py-1.5 text-xs font-medium cursor-pointer transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)] ${
                  filter === tab.id
                    ? "bg-[var(--accent)] text-[var(--accent-contrast)] font-semibold"
                    : "border border-[var(--border)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <div className="relative w-full sm:w-72">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-muted)]" />
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Filter structures..."
              aria-label="Filter starting structures"
              className="w-full rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] py-2 pl-9 pr-3 text-xs text-[var(--text-primary)] focus:border-[var(--accent)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]"
            />
          </div>
        </div>

        {loading && (
          <div className="mt-8 text-xs text-[var(--text-secondary)]">Loading starting structures...</div>
        )}
        {error && (
          <div role="alert" className="mt-8 rounded-xl border border-[var(--err)]/40 bg-[var(--err-soft)] p-4 text-xs text-[var(--flow-emission)]">
            <strong>Error:</strong>{" "}
            {error}
          </div>
        )}

        <motion.div {...revealProps(reduced)} className="mt-8 grid gap-5 md:grid-cols-2 lg:grid-cols-3">
          {visible.map((bp) => {
            const nodeCount = bp.diagram?.nodes?.length || 0;
            const edgeCount = bp.diagram?.edges?.length || 0;
            const scope = (bp.diagram?.project?.scope || "cradle_to_gate").replace(/_/g, " ");
            return (
              <Card key={bp.id} interactive className="flex flex-col justify-between gap-4">
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <Badge tone="emerald">{scope}</Badge>
                    <span className="font-mono text-[11px] text-[var(--text-muted)]">
                      {nodeCount} nodes · {edgeCount} flows
                    </span>
                  </div>
                  <h2 className="mt-3 font-[var(--font-display)] text-lg font-bold">{bp.name}</h2>
                  <p className="mt-1.5 text-xs leading-relaxed text-[var(--text-secondary)]">
                    {bp.description || "Universal structural scaffold ready for inventory input."}
                  </p>
                </div>

                <div className="flex flex-wrap gap-2 pt-2 border-t border-[var(--border)]">
                  <a href={`/app.html?blueprint=${encodeURIComponent(bp.id)}`} className="flex-1">
                    <Button variant="lime" size="sm" className="w-full">
                      <span>Use Structure</span>
                      <ArrowRight className="h-3.5 w-3.5" />
                    </Button>
                  </a>
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => setPreviewBp(bp)}
                    aria-label={`Preview ${bp.name}`}
                  >
                    <Eye className="h-3.5 w-3.5" />
                    <span>Preview</span>
                  </Button>
                </div>
              </Card>
            );
          })}
        </motion.div>

        {!loading && visible.length === 0 && (
          <div className="mt-8 rounded-2xl border border-[var(--border)] bg-[var(--bg-surface)] p-8 text-center text-xs text-[var(--text-secondary)]">
            No starting structures matched your filter.{" "}
            <button
              type="button"
              onClick={() => {
                setFilter("all");
                setQuery("");
              }}
              className="text-[var(--accent)] underline cursor-pointer bg-transparent border-0"
            >
              Reset filters
            </button>
          </div>
        )}
      </section>

      <Modal
        open={Boolean(previewBp)}
        onClose={() => setPreviewBp(null)}
        title={previewBp?.name || "Structure Preview"}
        badge={previewBp?.diagram?.project?.scope?.replace(/_/g, " ") || "structure"}
      >
        {previewBp && (
          <div className="space-y-4 text-xs">
            <p className="text-[var(--text-secondary)] leading-relaxed">{previewBp.description}</p>
            <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-elevated)] p-3">
              <div className="font-mono text-[11px] uppercase tracking-wider text-[var(--text-muted)] mb-2">
                Included Nodes ({previewBp.diagram?.nodes?.length || 0})
              </div>
              <div className="flex flex-wrap gap-1.5">
                {(previewBp.diagram?.nodes || []).map((n) => (
                  <span
                    key={n.id}
                    className="rounded-md border border-[var(--border)] bg-[var(--bg-surface)] px-2 py-1 font-mono text-[11px]"
                  >
                    {n.name || n.id}
                  </span>
                ))}
              </div>
            </div>
            <div className="flex justify-end gap-2">
              <Button variant="secondary" size="sm" onClick={() => setPreviewBp(null)}>
                Close
              </Button>
              <a href={`/app.html?blueprint=${encodeURIComponent(previewBp.id)}`}>
                <Button variant="lime" size="sm">
                  <span>Open in Workspace</span>
                  <ArrowRight className="h-3.5 w-3.5" />
                </Button>
              </a>
            </div>
          </div>
        )}
      </Modal>

      <SiteFooter />
    </div>
  );
}
