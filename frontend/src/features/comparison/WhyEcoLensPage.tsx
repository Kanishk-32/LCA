import {
  ArrowRight,
  Bot,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Database,
  ExternalLink,
  FileSpreadsheet,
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
  { id: "all", label: "All Dimensions" },
  { id: "modeling", label: "Modeling & UX" },
  { id: "transparency", label: "Transparency & QA" },
  { id: "ecosystem", label: "Data & Licensing" },
];

export function WhyEcoLensPage() {
  const reduceMotion = useReducedMotion();
  const [filter, setFilter] = useState<ComparisonCategory>("all");
  const [expandedRow, setExpandedRow] = useState<string | null>("interface");
  const [workflowTab, setWorkflowTab] = useState<"ecolens" | "legacy">("ecolens");

  const visibleRows =
    filter === "all"
      ? COMPARISON_ROWS
      : COMPARISON_ROWS.filter((row) => row.category === filter);

  const fadeProps = reduceMotion
    ? {}
    : {
        initial: { opacity: 0, y: 14 },
        whileInView: { opacity: 1, y: 0 },
        viewport: { once: true, amount: 0.2 },
        transition: { duration: 0.32 },
      };

  return (
    <div className="min-h-screen bg-[var(--bg-app)] text-[var(--text-primary)] font-[var(--font-sans)]">
      <SiteNav active="why-ecolens" transparentHero />

      <main>
        {/* Hero Section */}
        <section className="relative overflow-hidden bg-[var(--bg-app)] text-[var(--text-primary)] border-b border-[var(--border)]">
          <div className="absolute inset-0 pointer-events-none">
            <img
              src="/assets/canopy-hydrology.jpg"
              alt="Aerial misty emerald river winding through conifer valley"
              className="h-full w-full object-cover object-center opacity-15 dark:opacity-45"
            />
            <div className="absolute inset-0 bg-gradient-to-br from-[var(--bg-app)]/95 via-[var(--bg-app)]/85 to-[var(--bg-subtle)]/90" />
          </div>

          <div className="relative mx-auto max-w-7xl px-4 py-16 sm:px-6 sm:py-24">
            <motion.div
              initial={reduceMotion ? undefined : { opacity: 0, y: 12 }}
              animate={reduceMotion ? undefined : { opacity: 1, y: 0 }}
              transition={{ duration: 0.35 }}
              className="max-w-3xl"
            >
              <Badge tone="lime" className="mb-4">
                <Sparkles className="h-3 w-3" />
                <span>Honest Platform Comparison · Checked Dec 16, 2026</span>
              </Badge>
              <h1 className="font-[var(--font-display)] text-3xl sm:text-5xl font-extrabold tracking-tight text-[var(--text-primary)] leading-[1.08]">
                Visual Scientific Rigor.<br />Without Legacy Friction.
              </h1>
              <p className="mt-5 text-sm sm:text-base leading-relaxed text-[var(--text-secondary)] max-w-2xl">
                Simplified carbon calculators hide assumptions behind single multipliers, while legacy industrial tools scatter product systems across dense nested tables. ECO Lens pairs a visual node-and-edge graph, an inspectable Leontief matrix solver, and an offline-capable 4-layer Agent in one workspace.
              </p>
              <div className="mt-7 flex flex-wrap items-center gap-3">
                <a href="/app.html">
                  <Button variant="lime" size="lg">
                    <span>Launch Interactive Workspace</span>
                    <ArrowRight className="h-4 w-4" />
                  </Button>
                </a>
                <a href="#comparison-matrix">
                  <Button variant="secondary" size="lg">
                    <span>Inspect Feature Matrix</span>
                  </Button>
                </a>
              </div>
            </motion.div>

            {/* Capability Strip */}
            <div className="mt-12 grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
              {ECOLENS_CAPABILITY_METRICS.map((m) => (
                <div
                  key={m.label}
                  className="rounded-2xl border border-[var(--border-strong)] bg-[var(--bg-surface)]/85 p-4 backdrop-blur-md"
                >
                  <div className="font-[var(--font-mono)] text-2xl sm:text-3xl font-bold text-[var(--brand)] dark:text-[#B7E47B]">
                    {m.value}
                  </div>
                  <div className="mt-1 text-xs font-semibold text-[var(--text-primary)]">{m.label}</div>
                  <div className="mt-0.5 text-[11px] leading-snug text-[var(--text-secondary)]">{m.detail}</div>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Core Differentiators + Editorial Photography */}
        <section className="mx-auto max-w-7xl px-4 py-14 sm:px-6 sm:py-20">
          <motion.div {...fadeProps} className="grid gap-8 lg:grid-cols-12 items-center">
            <div className="lg:col-span-5">
              <div className="overflow-hidden rounded-2xl border border-[var(--border-strong)] bg-[var(--bg-surface)]">
                <img
                  src="/assets/canopy-lab.jpg"
                  alt="Environmental research glassware with botanical plant fibers and recycled aluminum"
                  loading="lazy"
                  className="h-72 sm:h-96 w-full object-cover"
                />
                <div className="border-t border-[var(--border)] px-4 py-3 text-xs text-[var(--text-secondary)]">
                  Built for physical process modeling: material mass balance, energy utilities, emissions, and avoided recycling credits.
                </div>
              </div>
            </div>

            <div className="lg:col-span-7 grid gap-4 sm:grid-cols-2">
              <Card interactive elevated>
                <GitBranch className="h-5 w-5 text-[var(--material)]" />
                <h3 className="mt-3 font-[var(--font-display)] text-sm font-bold">Visual Sub-Diagrams & Boundaries</h3>
                <p className="mt-1.5 text-xs leading-relaxed text-[var(--text-secondary)]">
                  Organize flows visually across cradle, gate, use, and grave. Drill directly into nested unit processes and adjust foreground boundaries live.
                </p>
              </Card>

              <Card interactive elevated>
                <Bot className="h-5 w-5 text-[var(--accent)]" />
                <h3 className="mt-3 font-[var(--font-display)] text-sm font-bold">Zero-Token 4-Layer Agent</h3>
                <p className="mt-1.5 text-xs leading-relaxed text-[var(--text-secondary)]">
                  Rejects imaginary prompts cleanly, unpacks real database exchanges via multi-hop lookup, or runs strictly offline in No-Database mode from your own values.
                </p>
              </Card>

              <Card interactive elevated>
                <ShieldCheck className="h-5 w-5 text-[var(--energy)]" />
                <h3 className="mt-3 font-[var(--font-display)] text-sm font-bold">11-Gate ISO-Aligned Checks</h3>
                <p className="mt-1.5 text-xs leading-relaxed text-[var(--text-secondary)]">
                  Never fails silently on mismatched units or missing characterization factors—validates mass/energy balance and assigns A/B/C/Blocked grades.
                </p>
              </Card>

              <Card interactive elevated>
                <Database className="h-5 w-5 text-[var(--product)]" />
                <h3 className="mt-3 font-[var(--font-display)] text-sm font-bold">Web + Native Offline Desktop</h3>
                <p className="mt-1.5 text-xs leading-relaxed text-[var(--text-secondary)]">
                  Run quick studies in the browser or install standalone macOS (.dmg) and Windows (.exe) bundles with local EcoSpold v1 & openLCA database indexing.
                </p>
              </Card>
            </div>
          </motion.div>
        </section>

        {/* Interactive Comparison Matrix */}
        <section id="comparison-matrix" className="border-y border-[var(--border)] bg-[var(--bg-subtle)] py-14 sm:py-20">
          <div className="mx-auto max-w-7xl px-4 sm:px-6">
            <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
              <div>
                <Badge tone="emerald">Evidence-Based Matrix</Badge>
                <h2 className="mt-2 font-[var(--font-display)] text-2xl sm:text-3xl font-bold">
                  How ECO Lens Compares Across the Ecosystem
                </h2>
                <p className="mt-1.5 max-w-2xl text-xs sm:text-sm text-[var(--text-secondary)]">
                  Equivalent tools serve different audiences—from programmable Python frameworks like Brightway to enterprise suites like Sphera and SimaPro. Click any row for architecture notes.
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

            <div className="mt-6 overflow-x-auto rounded-2xl border border-[var(--border-strong)] bg-[var(--bg-surface)] shadow-sm">
              <table className="w-full min-w-[920px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-[var(--border)] bg-[var(--bg-elevated)] text-[var(--text-primary)]">
                    <th className="p-3.5 font-bold w-48">Dimension</th>
                    <th className="p-3.5 font-bold text-[var(--accent)] bg-[rgba(30,117,80,0.16)] w-64">ECO Lens</th>
                    <th className="p-3.5 font-semibold">openLCA 2</th>
                    <th className="p-3.5 font-semibold">SimaPro</th>
                    <th className="p-3.5 font-semibold">Sphera (GaBi)</th>
                    <th className="p-3.5 font-semibold">Brightway</th>
                    <th className="p-3.5 font-semibold">Basic Calculators</th>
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
                        <td className="p-3.5 align-top font-semibold text-[var(--text-primary)]">
                          <button
                            type="button"
                            onClick={() => setExpandedRow(isOpen ? null : row.id)}
                            className="flex w-full items-start justify-between gap-2 text-left cursor-pointer"
                          >
                            <span>{row.dimension}</span>
                            {isOpen ? <ChevronUp className="h-3.5 w-3.5 shrink-0 text-[var(--accent)]" /> : <ChevronDown className="h-3.5 w-3.5 shrink-0 text-[var(--text-muted)]" />}
                          </button>
                          {isOpen && (
                            <p className="mt-2 text-[11px] font-normal leading-relaxed text-[var(--text-secondary)]">
                              {row.detail}
                            </p>
                          )}
                        </td>
                        <td className="p-3.5 align-top font-medium text-[var(--text-primary)] bg-[rgba(30,117,80,0.09)]">
                          <div className="flex items-start gap-1.5">
                            <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--accent)]" />
                            <span>{row.ecolens}</span>
                          </div>
                        </td>
                        <td className="p-3.5 align-top text-[var(--text-secondary)]">{row.openlca}</td>
                        <td className="p-3.5 align-top text-[var(--text-secondary)]">{row.simapro}</td>
                        <td className="p-3.5 align-top text-[var(--text-secondary)]">{row.sphera}</td>
                        <td className="p-3.5 align-top text-[var(--text-secondary)]">{row.brightway}</td>
                        <td className="p-3.5 align-top text-[var(--text-muted)]">{row.calculators}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {/* Verified Sources Strip */}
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
                  <div className="mt-1.5 font-[var(--font-mono)] text-[10px] text-[var(--text-muted)]">Verified {src.checked}</div>
                </a>
              ))}
            </div>
          </div>
        </section>

        {/* Side-by-Side Illustrative Workflow Switcher */}
        <section className="mx-auto max-w-7xl px-4 py-14 sm:px-6 sm:py-20">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
            <div>
              <Badge tone="blue">Representative Workflow Illustration</Badge>
              <h2 className="mt-2 font-[var(--font-display)] text-2xl sm:text-3xl font-bold">
                From Product Prompt to Auditable Matrix
              </h2>
            </div>
            <div className="inline-flex rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-1">
              <button
                type="button"
                onClick={() => setWorkflowTab("ecolens")}
                className={`rounded-lg px-3 py-1.5 text-xs font-semibold cursor-pointer ${
                  workflowTab === "ecolens" ? "bg-[var(--brand)] text-[#F6F5EF]" : "text-[var(--text-secondary)]"
                }`}
              >
                ECO Lens Visual + Agent Flow
              </button>
              <button
                type="button"
                onClick={() => setWorkflowTab("legacy")}
                className={`rounded-lg px-3 py-1.5 text-xs font-semibold cursor-pointer ${
                  workflowTab === "legacy" ? "bg-[var(--brand)] text-[#F6F5EF]" : "text-[var(--text-secondary)]"
                }`}
              >
                Manual Form / Calculator Contrast
              </button>
            </div>
          </div>

          <Card elevated className="mt-6 p-5 sm:p-7">
            {workflowTab === "ecolens" ? (
              <div className="grid gap-4 md:grid-cols-4">
                {[
                  {
                    step: "01",
                    title: "Intent Gate & BOM / Multi-Hop",
                    desc: "Screens greetings vs real products, unpacks database exchanges or 54 sector routes, and asks sensitivity-ranked questions.",
                  },
                  {
                    step: "02",
                    title: "Connected Flow Diagram",
                    desc: "Material, energy, transport, avoided credits, and emissions materialize as an editable canvas with boundary checks.",
                  },
                  {
                    step: "03",
                    title: "Leontief & Multi-Method Solve",
                    desc: "Solves B · (A⁻¹ f) across IPCC AR6 GWP100, EF v3.1, ReCiPe 2016, Scope 1/2/3 split, and 250+ Monte Carlo iterations.",
                  },
                  {
                    step: "04",
                    title: "11-Gate QA & Export",
                    desc: "Assigns Grade A/B/C/Blocked, logs every assumption source, and exports openLCA JSON-LD, CSV, or native JSON.",
                  },
                ].map((item) => (
                  <div key={item.step} className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
                    <div className="font-[var(--font-mono)] text-xs font-bold text-[var(--accent)]">STEP {item.step}</div>
                    <h3 className="mt-1.5 font-[var(--font-display)] text-sm font-bold">{item.title}</h3>
                    <p className="mt-1.5 text-xs leading-relaxed text-[var(--text-secondary)]">{item.desc}</p>
                  </div>
                ))}
              </div>
            ) : (
              <div className="grid gap-4 md:grid-cols-2">
                <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
                  <div className="text-xs font-bold text-[var(--energy)]">Basic Carbon Calculators</div>
                  <p className="mt-2 text-xs leading-relaxed text-[var(--text-secondary)]">
                    Require entering isolated spend or weight numbers into static forms, rarely check mass balance or unit compatibility, and return a single carbon figure with hidden emission factors.
                  </p>
                </div>
                <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
                  <div className="text-xs font-bold text-[var(--product)]">Traditional Desktop LCA Suites</div>
                  <p className="mt-2 text-xs leading-relaxed text-[var(--text-secondary)]">
                    Offer comprehensive databases and rigorous matrix math, yet require manually searching thousands of elementary flows across nested dialogs before drafting a single screening model.
                  </p>
                </div>
              </div>
            )}
          </Card>
        </section>

        {/* Data Formats, Licensing & Honest Limitations */}
        <section className="border-t border-[var(--border)] bg-[var(--bg-subtle)] py-14 sm:py-16">
          <div className="mx-auto max-w-7xl px-4 sm:px-6 grid gap-6 md:grid-cols-2">
            <Card>
              <div className="flex items-center gap-2">
                <FileSpreadsheet className="h-4 w-4 text-[var(--material)]" />
                <h3 className="font-[var(--font-display)] text-base font-bold">Open Formats & Local Ownership</h3>
              </div>
              <p className="mt-2 text-xs leading-relaxed text-[var(--text-secondary)]">
                Import EcoSpold v1 archives, openLCA JSON-LD / ZIP packs, CSV/Excel tables, and parameter sheets. Export projects to EcoLens JSON, openLCA JSON-LD, or CSV without vendor lock-in.
              </p>
            </Card>

            <Card>
              <div className="flex items-center gap-2">
                <Layers className="h-4 w-4 text-[var(--accent)]" />
                <h3 className="font-[var(--font-display)] text-base font-bold">License & Honest Scope Notes</h3>
              </div>
              <p className="mt-2 text-xs leading-relaxed text-[var(--text-secondary)]">
                ECO Lens is released under <span className="font-[var(--font-mono)] text-[var(--text-primary)]">PolyForm-Noncommercial-1.0.0</span> (free for personal, academic, and noncommercial engineering work). Paid third-party LCI databases remain subject to their own licenses, and desktop installers currently publish SHA-256 checksums without commercial CA Authenticode signing.
              </p>
            </Card>
          </div>
        </section>

        {/* Final CTA */}
        <section className="mx-auto max-w-7xl px-4 py-16 sm:px-6 text-center">
          <h2 className="font-[var(--font-display)] text-2xl sm:text-4xl font-extrabold">
            Inspect Every Flow. Verify Every Impact.
          </h2>
          <p className="mx-auto mt-3 max-w-xl text-xs sm:text-sm text-[var(--text-secondary)]">
            Start directly in the visual canvas, explore a worked example, or let the offline-capable Agent draft a structured model for review.
          </p>
          <div className="mt-6 flex flex-wrap justify-center gap-3">
            <a href="/app.html">
              <Button variant="lime" size="lg">
                <span>Open Editor Workspace</span>
                <ArrowRight className="h-4 w-4" />
              </Button>
            </a>
            <a href="/app.html?agent=1">
              <Button variant="secondary" size="lg">Try Guided LCA Agent</Button>
            </a>
          </div>
        </section>
      </main>
      <SiteFooter />
    </div>
  );
}
