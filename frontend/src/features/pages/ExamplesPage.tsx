import { ArrowRight, Eye, Search } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { useEffect, useMemo, useState } from "react";
import { requestJson } from "../../api/client";
import type { ProjectDiagram } from "../../api/types";
import { PageHero } from "../../components/site/PageHero";
import { SiteFooter } from "../../components/site/SiteFooter";
import { revealProps } from "../../components/site/motion";
import { Badge, Button, Card, Modal } from "../../design-system";

interface TemplateItem {
  id: string;
  name: string;
  description?: string;
  data_status?: string;
  diagram: ProjectDiagram;
}

export function ExamplesPage() {
  const reduced = Boolean(useReducedMotion());
  const [templates, setTemplates] = useState<TemplateItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [scopeFilter, setScopeFilter] = useState("all");
  const [query, setQuery] = useState("");
  const [inspectItem, setInspectItem] = useState<TemplateItem | null>(null);

  useEffect(() => {
    let cancelled = false;
    requestJson<TemplateItem[]>("/api/templates")
      .then((res) => {
        if (!cancelled) setTemplates(res || []);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Failed to load worked examples");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const scopes = useMemo(() => {
    const vals = new Set<string>();
    templates.forEach((t) => {
      if (t.diagram?.project?.scope) vals.add(t.diagram.project.scope);
    });
    return ["all", ...Array.from(vals)];
  }, [templates]);

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    return templates.filter((t) => {
      const sc = t.diagram?.project?.scope || "";
      if (scopeFilter !== "all" && sc !== scopeFilter) return false;
      if (!q) return true;
      return `${t.id} ${t.name} ${t.description || ""}`.toLowerCase().includes(q);
    });
  }, [templates, scopeFilter, query]);

  return (
    <div className="min-h-[100svh] bg-[var(--bg-app)] text-[var(--text-primary)] font-[var(--font-sans)] overflow-x-clip">
      <PageHero
        active="resources"
        eyebrow="Worked Reference Examples"
        title="Complete product models ready to inspect and modify."
        description="Open validated reference diagrams covering industrial chemicals, circular packaging recycling, renewable vs. regional electricity systems, and cradle-to-grave battery chains."
        imageSrc="/assets/hero-forest.jpg"
        imageAlt="Forest canopy overlooking industrial and natural carbon flows"
        actions={
          <a href="/app.html?template=granular_urea_boundaries">
            <Button variant="lime" size="lg">
              <span>Inspect Urea Benchmark</span>
              <ArrowRight className="h-4 w-4" />
            </Button>
          </a>
        }
      />

      <section className="mx-auto max-w-7xl px-4 py-16 sm:px-6 sm:py-20">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex flex-wrap gap-2">
            {scopes.map((sc) => (
              <button
                key={sc}
                type="button"
                onClick={() => setScopeFilter(sc)}
                className={`rounded-full px-3.5 py-1.5 text-xs font-medium cursor-pointer capitalize transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)] ${
                  scopeFilter === sc
                    ? "bg-[var(--accent)] text-[var(--accent-contrast)] font-semibold"
                    : "border border-[var(--border)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }`}
              >
                {sc === "all" ? "All Scopes" : sc.replace(/_/g, " ")}
              </button>
            ))}
          </div>

          <div className="relative w-full sm:w-72">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-muted)]" />
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search worked examples..."
              aria-label="Search worked examples"
              className="w-full rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] py-2 pl-9 pr-3 text-xs text-[var(--text-primary)] focus:border-[var(--accent)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]"
            />
          </div>
        </div>

        {loading && (
          <div className="mt-8 text-xs text-[var(--text-secondary)]">Loading worked examples...</div>
        )}
        {error && (
          <div role="alert" className="mt-8 rounded-xl border border-[var(--err)]/40 bg-[var(--err-soft)] p-4 text-xs text-[var(--flow-emission)]">
            <strong>Error:</strong> {error}
          </div>
        )}

        <motion.div {...revealProps(reduced)} className="mt-8 grid gap-5 md:grid-cols-2 lg:grid-cols-3">
          {visible.map((tmpl) => {
            const fu = tmpl.diagram?.project?.functional_unit;
            const nodeCount = tmpl.diagram?.nodes?.length || 0;
            const edgeCount = tmpl.diagram?.edges?.length || 0;
            return (
              <Card key={tmpl.id} interactive className="flex flex-col justify-between gap-4">
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <Badge tone="blue">
                      {(tmpl.diagram?.project?.scope || "lca").replace(/_/g, " ")}
                    </Badge>
                    <span className="font-mono text-[11px] text-[var(--text-muted)]">
                      {nodeCount} nodes · {edgeCount} edges
                    </span>
                  </div>
                  <h2 className="mt-3 font-[var(--font-display)] text-lg font-bold">{tmpl.name}</h2>
                  <p className="mt-1.5 text-xs leading-relaxed text-[var(--text-secondary)]">
                    {tmpl.description || "Complete worked lifecycle model ready to calculate."}
                  </p>
                  {fu && (
                    <div className="mt-3 font-mono text-[11px] text-[var(--text-muted)]">
                      FU: {fu.amount} {fu.unit} · Method: {tmpl.diagram?.project?.method || "IPCC AR6"}
                    </div>
                  )}
                </div>

                <div className="flex flex-wrap gap-2 pt-2 border-t border-[var(--border)]">
                  <a href={`/app.html?template=${encodeURIComponent(tmpl.id)}`} className="flex-1">
                    <Button variant="lime" size="sm" className="w-full">
                      <span>Open Example</span>
                      <ArrowRight className="h-3.5 w-3.5" />
                    </Button>
                  </a>
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => setInspectItem(tmpl)}
                    aria-label={`Inspect ${tmpl.name}`}
                  >
                    <Eye className="h-3.5 w-3.5" />
                    <span>Details</span>
                  </Button>
                </div>
              </Card>
            );
          })}
        </motion.div>
      </section>

      <Modal
        open={Boolean(inspectItem)}
        onClose={() => setInspectItem(null)}
        title={inspectItem?.name || "Example Details"}
        badge={inspectItem?.diagram?.project?.method || "LCIA"}
      >
        {inspectItem && (
          <div className="space-y-4 text-xs">
            <p className="text-[var(--text-secondary)] leading-relaxed">{inspectItem.description}</p>
            <div className="grid grid-cols-2 gap-3 rounded-xl border border-[var(--border)] bg-[var(--bg-elevated)] p-3 font-mono text-[11px]">
              <div>
                <div className="text-[var(--text-muted)]">Functional Unit</div>
                <div className="mt-0.5 font-semibold text-[var(--text-primary)]">
                  {inspectItem.diagram?.project?.functional_unit?.amount}{" "}
                  {inspectItem.diagram?.project?.functional_unit?.unit}
                </div>
              </div>
              <div>
                <div className="text-[var(--text-muted)]">Boundary Scope</div>
                <div className="mt-0.5 font-semibold text-[var(--text-primary)]">
                  {(inspectItem.diagram?.project?.scope || "").replace(/_/g, " ")}
                </div>
              </div>
            </div>
            <div className="flex justify-end gap-2">
              <Button variant="secondary" size="sm" onClick={() => setInspectItem(null)}>
                Close
              </Button>
              <a href={`/app.html?template=${encodeURIComponent(inspectItem.id)}`}>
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
