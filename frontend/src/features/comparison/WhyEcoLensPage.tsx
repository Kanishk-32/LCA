import {
  ArrowRight,
  Bot,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Database,
  ExternalLink,
  GitBranch,
  Layers,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { useState } from "react";
import { SiteFooter } from "../../components/site/SiteFooter";
import { SiteNav } from "../../components/site/SiteNav";
import { Badge, Button, Card } from "../../design-system";
import {
  COMPARISON_ROWS,
  type ComparisonCategory,
  ECOLENS_CAPABILITY_METRICS,
  VERIFIED_SOURCES,
} from "./comparisonData";

const CATEGORY_FILTERS: Array<{ id: ComparisonCategory; label: string }> = [
  { id: "all", label: "All" },
  { id: "modeling", label: "Modeling & UX" },
  { id: "transparency", label: "Transparency & QA" },
  { id: "ecosystem", label: "Formats & License" },
];

export function WhyEcoLensPage() {
  const reduceMotion = useReducedMotion();
  const [filter, setFilter] = useState<ComparisonCategory>("all");
  const [expandedRow, setExpandedRow] = useState<string | null>(null);

  const visibleRows =
    filter === "all"
      ? COMPARISON_ROWS
      : COMPARISON_ROWS.filter((row) => row.category === filter);

  return (
    <div className="min-h-[100svh] bg-[var(--bg-app)] text-[var(--text-primary)] font-[var(--font-sans)] overflow-x-clip">
      <SiteNav active="why-ecolens" />

      <main id="main-content">
        {/* Concise Header */}
        <section className="relative overflow-hidden bg-[var(--bg-app)] border-b border-[var(--border)]">
          <div className="absolute inset-0 pointer-events-none">
            <img
              src="/assets/canopy-hydrology.jpg"
              width={1280}
              height={720}
              alt="Aerial river valley landscape"
              className="h-full w-full object-cover object-center opacity-15 dark:opacity-35"
            />
            <div className="absolute inset-0 bg-gradient-to-br from-[var(--bg-app)]/95 via-[var(--bg-app)]/88 to-[var(--bg-subtle)]/92" />
          </div>

          <div className="relative mx-auto max-w-7xl px-4 py-12 sm:px-6 sm:py-14">
            <motion.div
              initial={reduceMotion ? undefined : { opacity: 0, y: 10 }}
              animate={reduceMotion ? undefined : { opacity: 1, y: 0 }}
              transition={{ duration: 0.28 }}
              className="max-w-2xl"
            >
              <Badge tone="lime" className="mb-3">
                <Sparkles className="h-3 w-3" />
                <span>Factual Overview · Verified Dec 17, 2026</span>
              </Badge>
              <h1 className="font-[var(--font-display)] text-3xl sm:text-4xl font-extrabold tracking-tight leading-tight">
                Why EcoLens
              </h1>
              <p className="mt-3 text-sm leading-relaxed text-[var(--text-secondary)]">
                A visual flow-graph LCA workspace with an inspectable Leontief matrix solver (B · A⁻¹ f), 12 core automated QA gates, live/custom grid factors, and an offline planning Agent.
              </p>
              <div className="mt-5 flex flex-wrap items-center gap-3">
                <a href="/app.html">
                  <Button variant="lime" size="md">
                    <span>Launch Workspace</span>
                    <ArrowRight className="h-4 w-4" />
                  </Button>
                </a>
                <a href="#comparison-matrix">
                  <Button variant="secondary" size="md">
                    <span>View Feature Matrix</span>
                  </Button>
                </a>
              </div>
            </motion.div>

            {/* Capability Strip */}
            <div className="mt-8 grid grid-cols-2 lg:grid-cols-4 gap-3">
              {ECOLENS_CAPABILITY_METRICS.map((m) => (
                <div
                  key={m.label}
                  className="rounded-xl border border-[var(--border-strong)] bg-[var(--bg-surface)]/95 px-4 py-3 shadow-[var(--shadow-sm)]"
                >
                  <div className="font-[var(--font-mono)] text-2xl font-bold text-[var(--brand)] dark:text-[#B7E47B]">
                    {m.value}
                  </div>
                  <div className="mt-0.5 text-xs font-semibold">{m.label}</div>
                  <div className="text-[11px] text-[var(--text-secondary)]">{m.detail}</div>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Compact Highlights */}
        <section className="mx-auto max-w-7xl px-4 py-10 sm:px-6">
          <div className="grid gap-6 lg:grid-cols-12 items-center">
            <div className="lg:col-span-4 overflow-hidden rounded-2xl border border-[var(--border-strong)] bg-[var(--bg-surface)]">
              <img
                src="/assets/canopy-lab.jpg"
                width={1280}
                height={853}
                alt="Environmental materials research laboratory"
                loading="lazy"
                className="h-56 w-full object-cover"
              />
            </div>

            <div className="lg:col-span-8 grid gap-3 sm:grid-cols-2">
              <Card elevated>
                <div className="flex items-center gap-2 text-xs font-bold">
                  <GitBranch className="h-4 w-4 text-[var(--material)]" />
                  <span>Visual Flow &amp; Sub-Diagrams</span>
                </div>
                <p className="mt-1.5 text-xs text-[var(--text-secondary)]">
                  Model cradle, gate, use, and grave stages on one canvas with nested sub-processes and inline balances.
                </p>
              </Card>

              <Card elevated>
                <div className="flex items-center gap-2 text-xs font-bold">
                  <Bot className="h-4 w-4 text-[var(--accent)]" />
                  <span>Offline-Capable Planning Agent</span>
                </div>
                <p className="mt-1.5 text-xs text-[var(--text-secondary)]">
                  Drafts sector pipelines without API tokens, rejects non-physical prompts, and runs in Hybrid or No-DB mode.
                </p>
              </Card>

              <Card elevated>
                <div className="flex items-center gap-2 text-xs font-bold">
                  <ShieldCheck className="h-4 w-4 text-[var(--energy)]" />
                  <span>12 Core QA Checks</span>
                </div>
                <p className="mt-1.5 text-xs text-[var(--text-secondary)]">
                  Flags unit mismatches, double counting, missing factors, and unverified renewable claims before export.
                </p>
              </Card>

              <Card elevated>
                <div className="flex items-center gap-2 text-xs font-bold">
                  <Database className="h-4 w-4 text-[var(--product)]" />
                  <span>Open Formats &amp; Desktop App</span>
                </div>
                <p className="mt-1.5 text-xs text-[var(--text-secondary)]">
                  Import EcoSpold v1 &amp; openLCA JSON-LD, export CSV/JSON-LD, or run offline via macOS/Windows installers.
                </p>
              </Card>
            </div>
          </div>
        </section>

        {/* Verified Feature Comparison Matrix */}
        <section id="comparison-matrix" className="border-y border-[var(--border)] bg-[var(--bg-subtle)] py-12">
          <div className="mx-auto max-w-7xl px-4 sm:px-6">
            <div className="flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
              <div>
                <h2 className="font-[var(--font-display)] text-2xl font-bold">
                  LCA Platform Comparison
                </h2>
                <p className="mt-1 text-xs text-[var(--text-secondary)]">
                  Factual summary from public vendor documentation. Click any dimension for context.
                </p>
              </div>

              <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filter comparison categories">
                {CATEGORY_FILTERS.map((cat) => {
                  const active = filter === cat.id;
                  return (
                    <button
                      key={cat.id}
                      type="button"
                      onClick={() => setFilter(cat.id)}
                      className={`rounded-lg border px-3 py-1.5 text-xs font-semibold transition-colors cursor-pointer ${
                        active
                          ? "border-[var(--accent)] bg-[var(--brand)] text-[#F6F5EF]"
                          : "border-[var(--border)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                      }`}
                    >
                      {cat.label}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="mt-5 overflow-x-auto rounded-2xl border border-[var(--border-strong)] bg-[var(--bg-surface)]">
              <table className="w-full min-w-[820px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-[var(--border)] bg-[var(--bg-elevated)] text-[var(--text-primary)]">
                    <th className="p-3 font-bold w-40">Dimension</th>
                    <th className="p-3 font-bold text-[var(--brand-hover)] dark:text-[#B7E47B] bg-[rgba(30,117,80,0.14)] w-56">EcoLens</th>
                    <th className="p-3 font-semibold">openLCA 2</th>
                    <th className="p-3 font-semibold">SimaPro</th>
                    <th className="p-3 font-semibold">Sphera (LCA for Experts)</th>
                    <th className="p-3 font-semibold">Brightway 2.5</th>
                  </tr>
                </thead>
                <tbody>
                  {visibleRows.map((row) => {
                    const isOpen = expandedRow === row.id;
                    return (
                      <tr
                        key={row.id}
                        className="border-b border-[var(--border)] last:border-b-0 hover:bg-[var(--bg-subtle)]/70 transition-colors"
                      >
                        <td className="p-3 align-top font-semibold text-[var(--text-primary)]">
                          <button
                            type="button"
                            onClick={() => setExpandedRow(isOpen ? null : row.id)}
                            className="flex w-full items-start justify-between gap-2 text-left cursor-pointer"
                          >
                            <span>{row.dimension}</span>
                            {isOpen ? (
                              <ChevronUp className="h-3.5 w-3.5 shrink-0 text-[var(--brand)] dark:text-[#B7E47B]" />
                            ) : (
                              <ChevronDown className="h-3.5 w-3.5 shrink-0 text-[var(--text-muted)]" />
                            )}
                          </button>
                          {isOpen && (
                            <p className="mt-1.5 text-[11px] font-normal leading-snug text-[var(--text-secondary)]">
                              {row.detail}
                            </p>
                          )}
                        </td>
                        <td className="p-3 align-top font-medium text-[var(--text-primary)] bg-[rgba(30,117,80,0.09)]">
                          <div className="flex items-start gap-1.5">
                            <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--brand)] dark:text-[#B7E47B]" />
                            <span>{row.ecolens}</span>
                          </div>
                        </td>
                        <td className="p-3 align-top text-[var(--text-secondary)]">{row.openlca}</td>
                        <td className="p-3 align-top text-[var(--text-secondary)]">{row.simapro}</td>
                        <td className="p-3 align-top text-[var(--text-secondary)]">{row.sphera}</td>
                        <td className="p-3 align-top text-[var(--text-secondary)]">{row.brightway}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {/* Verified Official Documentation Links */}
            <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {VERIFIED_SOURCES.map((src) => (
                <a
                  key={src.name}
                  href={src.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-3 hover:border-[var(--border-strong)] transition-colors"
                >
                  <div className="flex items-center justify-between gap-2 text-xs font-semibold">
                    <span>{src.name}</span>
                    <ExternalLink className="h-3 w-3 text-[var(--text-muted)]" />
                  </div>
                  <p className="mt-1 text-[11px] text-[var(--text-secondary)] leading-snug">{src.note}</p>
                  <div className="mt-1 font-[var(--font-mono)] text-[10px] text-[var(--text-muted)]">
                    Checked {src.checked}
                  </div>
                </a>
              ))}
            </div>

            <div className="mt-4 flex items-start gap-2 rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] px-4 py-3 text-[11px] text-[var(--text-secondary)]">
              <Layers className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--accent)]" />
              <span>
                <strong>Trademarks &amp; Licensing:</strong> openLCA (GreenDelta), SimaPro (PRé Sustainability), Sphera / LCA for Experts / GaBi (Sphera), and Brightway are trademarks of their respective owners. Summaries above reflect publicly documented features checked Dec 18, 2026 (openLCA 2, SimaPro Craft/Flow, Sphera MLC, Brightway 2.5); capabilities depend on edition and third-party database licenses. EcoLens itself is licensed under <span className="font-[var(--font-mono)]">Apache-2.0</span>.
              </span>
            </div>
          </div>
        </section>
      </main>
      <SiteFooter />
    </div>
  );
}
