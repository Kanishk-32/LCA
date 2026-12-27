import { ArrowRight, Bot, HelpCircle } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { useState } from "react";
import { PageHero } from "../../components/site/PageHero";
import { SiteFooter } from "../../components/site/SiteFooter";
import { CANOPY_EASE, MOTION_DURATIONS } from "../../components/site/motion";
import { Badge, Button, Card } from "../../design-system";
import { USE_CASE_DETAILS } from "./pagesData";

export function UseCasesPage() {
  const reduced = Boolean(useReducedMotion());
  const [activeId, setActiveId] = useState(USE_CASE_DETAILS[0].id);
  const selected = USE_CASE_DETAILS.find((u) => u.id === activeId) ?? USE_CASE_DETAILS[0];

  return (
    <div className="min-h-[100svh] bg-[var(--bg-app)] text-[var(--text-primary)] font-[var(--font-sans)] overflow-x-clip">
      <PageHero
        active="solutions"
        eyebrow="Industry & Research Solutions"
        title="One inspectable workspace across diverse industrial chains."
        description="Explore how engineers, material scientists, energy analysts, and researchers structure system boundaries and inventory inputs inside EcoLens. Each profile below is an illustrative modeling scenario linking to live starter graphs."
        imageSrc="/assets/hero-circular.jpg"
        imageAlt="Circular resource and manufacturing lifecycle"
        actions={
          <a href="/app.html">
            <Button variant="lime" size="lg">
              <span>Open Editor Workspace</span>
              <ArrowRight className="h-4 w-4" />
            </Button>
          </a>
        }
      />

      <section className="mx-auto max-w-7xl px-4 py-16 sm:px-6 sm:py-20">
        <div className="flex flex-wrap gap-2">
          {USE_CASE_DETAILS.map((uc) => {
            const active = uc.id === selected.id;
            return (
              <button
                key={uc.id}
                type="button"
                onClick={() => setActiveId(uc.id)}
                className={`rounded-full px-4 py-2 text-xs font-medium transition-colors cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)] ${
                  active
                    ? "bg-[var(--accent)] text-[var(--accent-contrast)] font-semibold"
                    : "border border-[var(--border)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }`}
              >
                {uc.sector}
              </button>
            );
          })}
        </div>

        <motion.div
          key={selected.id}
          initial={reduced ? false : { opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: MOTION_DURATIONS.standard, ease: CANOPY_EASE }}
          className="mt-6 grid gap-6 lg:grid-cols-12 items-start"
        >
          <Card className="lg:col-span-7 space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <Badge tone="emerald">{selected.sector}</Badge>
              <Badge tone="neutral">{selected.badge}</Badge>
            </div>
            <h2 className="font-[var(--font-display)] text-2xl sm:text-3xl font-extrabold tracking-tight">
              {selected.title}
            </h2>
            <p className="text-sm leading-relaxed text-[var(--text-secondary)]">
              {selected.summary}
            </p>

            <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-elevated)] p-4">
              <div className="font-mono text-[11px] uppercase tracking-wider text-[var(--accent)]">
                Recommended Boundary
              </div>
              <div className="mt-1 text-sm font-semibold">{selected.boundary}</div>
            </div>

            <div>
              <div className="font-mono text-[11px] uppercase tracking-wider text-[var(--text-muted)]">
                Key Assessment Questions
              </div>
              <ul className="mt-2.5 space-y-2 text-xs text-[var(--text-primary)] list-none p-0 m-0">
                {selected.questions.map((q) => (
                  <li key={q} className="flex items-start gap-2">
                    <HelpCircle className="h-4 w-4 text-[var(--brand)] shrink-0 mt-0.5" />
                    <span>{q}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div>
              <div className="font-mono text-[11px] uppercase tracking-wider text-[var(--text-muted)]">
                Typical Inventory Flows Tracked
              </div>
              <div className="mt-2.5 flex flex-wrap gap-2">
                {selected.typicalInputs.map((inp) => (
                  <span
                    key={inp}
                    className="rounded-lg border border-[var(--border)] bg-[var(--bg-elevated)] px-2.5 py-1 font-mono text-[11px] text-[var(--text-secondary)]"
                  >
                    {inp}
                  </span>
                ))}
              </div>
            </div>

            <div className="pt-2 flex flex-wrap gap-2.5">
              <a href={`/app.html?template=${encodeURIComponent(selected.recommendedTemplate)}`}>
                <Button variant="lime" size="md">
                  <span>Open Matching Worked Example</span>
                  <ArrowRight className="h-4 w-4" />
                </Button>
              </a>
              <a href={`/app.html?blueprint=${encodeURIComponent(selected.recommendedBlueprint)}`}>
                <Button variant="secondary" size="md">Start with Empty Structure</Button>
              </a>
              <a href="/app.html?agent=1">
                <Button variant="ghost" size="md">
                  <Bot className="h-4 w-4 text-[var(--accent)]" />
                  <span>Ask Agent</span>
                </Button>
              </a>
            </div>
          </Card>

          <div className="lg:col-span-5 overflow-hidden rounded-2xl border border-[var(--border)] bg-[var(--bg-surface)]">
            <img
              src={selected.image}
              alt={selected.sector}
              loading="lazy"
              decoding="async"
              className="h-72 w-full object-cover"
            />
            <div className="p-5 text-xs leading-relaxed text-[var(--text-secondary)]">
              Notice: Sector descriptions represent illustrative workflow applications of EcoLens’s
              visual canvas, Pint unit checks, and Scope 1/2/3 boundary engine. Always supply
              project-specific inventory quantities for compliance reporting.
            </div>
          </div>
        </motion.div>
      </section>

      <SiteFooter />
    </div>
  );
}
