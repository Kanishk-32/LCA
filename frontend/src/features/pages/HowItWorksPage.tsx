import { ArrowRight, CheckCircle2, ChevronLeft, ChevronRight, Layers } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { useState } from "react";
import { PageHero } from "../../components/site/PageHero";
import { SiteFooter } from "../../components/site/SiteFooter";
import { CANOPY_EASE, MOTION_DURATIONS, revealProps } from "../../components/site/motion";
import { Badge, Button, Card } from "../../design-system";
import { WORKFLOW_STAGES } from "./pagesData";

export function HowItWorksPage() {
  const reduced = Boolean(useReducedMotion());
  const [stageIdx, setStageIdx] = useState(0);
  const current = WORKFLOW_STAGES[stageIdx];

  return (
    <div className="min-h-[100svh] bg-[var(--bg-app)] text-[var(--text-primary)] font-[var(--font-sans)] overflow-x-clip">
      <PageHero
        active="how-it-works"
        eyebrow="Flow-to-Matrix Pipeline"
        title="How EcoLens turns product graphs into verified impacts."
        description="Every visual node and edge maps deterministically to standard ISO 14040/14044 Leontief matrix math—with explicit user control over boundaries, unit validation, and assumption provenance."
        imageSrc="/assets/hero-renewable.jpg"
        imageAlt="Solar and wind generation systems"
        actions={
          <>
            <a href="/app.html?blueprint=cradle_to_gate">
              <Button variant="lime" size="lg">
                <span>Try Cradle-to-Gate Canvas</span>
                <ArrowRight className="h-4 w-4" />
              </Button>
            </a>
            <a href="/methodology/">
              <Button variant="secondary" size="lg">Inspect Mathematical Spec</Button>
            </a>
          </>
        }
      />

      {/* Interactive 5-Stage Explorer */}
      <section className="mx-auto max-w-7xl px-4 py-16 sm:px-6 sm:py-20">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <Badge tone="emerald">Interactive 5-Stage Journey</Badge>
            <h2 className="mt-3 font-[var(--font-display)] text-2xl sm:text-4xl font-extrabold tracking-tight">
              Step through the modeling lifecycle
            </h2>
          </div>
          <div className="flex items-center gap-2">
            <Button
              variant="secondary"
              size="sm"
              aria-label="Previous workflow stage"
              onClick={() => setStageIdx((i) => Math.max(0, i - 1))}
              disabled={stageIdx === 0}
            >
              <ChevronLeft className="h-4 w-4" />
              <span>Prev</span>
            </Button>
            <span className="font-mono text-xs text-[var(--text-muted)] px-1">
              {current.step} / 0{WORKFLOW_STAGES.length}
            </span>
            <Button
              variant="secondary"
              size="sm"
              aria-label="Next workflow stage"
              onClick={() => setStageIdx((i) => Math.min(WORKFLOW_STAGES.length - 1, i + 1))}
              disabled={stageIdx === WORKFLOW_STAGES.length - 1}
            >
              <span>Next</span>
              <ChevronRight className="h-4 w-4" />
            </Button>
          </div>
        </div>

        {/* Stage Pills */}
        <div className="mt-6 grid grid-cols-2 sm:grid-cols-5 gap-2">
          {WORKFLOW_STAGES.map((st, idx) => {
            const active = idx === stageIdx;
            return (
              <button
                key={st.id}
                type="button"
                onClick={() => setStageIdx(idx)}
                className={`rounded-xl border px-3 py-3 text-left transition-colors cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)] ${
                  active
                    ? "border-[var(--accent)] bg-[var(--bg-elevated)]"
                    : "border-[var(--border)] bg-[var(--bg-surface)] hover:bg-[var(--bg-elevated)]"
                }`}
              >
                <div className="font-mono text-[10px] uppercase tracking-wider text-[var(--accent)]">
                  Step {st.step}
                </div>
                <div className="mt-1 text-xs font-semibold text-[var(--text-primary)]">{st.title}</div>
              </button>
            );
          })}
        </div>

        {/* Active Stage Card */}
        <motion.div
          key={current.id}
          initial={reduced ? false : { opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: MOTION_DURATIONS.standard, ease: CANOPY_EASE }}
          className="mt-6 rounded-2xl border border-[var(--border)] bg-[var(--bg-surface)] p-6 sm:p-8"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <Badge tone="emerald">Stage {current.step}</Badge>
            <span className="font-mono text-xs text-[var(--text-muted)]">
              Output: {current.output}
            </span>
          </div>
          <h3 className="mt-3 font-[var(--font-display)] text-2xl font-extrabold">{current.title}</h3>
          <p className="mt-2 max-w-3xl text-sm leading-relaxed text-[var(--text-secondary)]">
            {current.shortDesc}
          </p>

          <div className="mt-6 grid gap-5 md:grid-cols-2">
            <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-elevated)] p-5">
              <div className="font-mono text-xs uppercase tracking-wider text-[var(--accent)]">
                What You Control Manually
              </div>
              <ul className="mt-3 space-y-2 text-xs text-[var(--text-primary)] list-none p-0 m-0">
                {current.youControl.map((item) => (
                  <li key={item} className="flex items-start gap-2">
                    <Layers className="h-3.5 w-3.5 text-[var(--accent)] shrink-0 mt-0.5" />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-elevated)] p-5">
              <div className="font-mono text-xs uppercase tracking-wider text-[var(--brand)]">
                Automated Checks &amp; Engine Guarantees
              </div>
              <ul className="mt-3 space-y-2 text-xs text-[var(--text-primary)] list-none p-0 m-0">
                {current.ecolensChecks.map((item) => (
                  <li key={item} className="flex items-start gap-2">
                    <CheckCircle2 className="h-3.5 w-3.5 text-[var(--brand)] shrink-0 mt-0.5" />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </motion.div>

        {/* Quick Links Row */}
        <motion.div {...revealProps(reduced)} className="mt-10 grid gap-4 md:grid-cols-3">
          <Card interactive>
            <h3 className="font-[var(--font-display)] text-base font-bold">Start from a Structure</h3>
            <p className="mt-1.5 text-xs text-[var(--text-secondary)]">
              Pick Cradle-to-Gate, Gate-to-Gate, Circular Reuse, or Blank Canvas.
            </p>
            <a href="/structures/" className="mt-3 inline-flex items-center gap-1 text-xs font-semibold text-[var(--accent)]">
              <span>Browse Structures</span>
              <ArrowRight className="h-3.5 w-3.5" />
            </a>
          </Card>

          <Card interactive>
            <h3 className="font-[var(--font-display)] text-base font-bold">Inspect Worked Examples</h3>
            <p className="mt-1.5 text-xs text-[var(--text-secondary)]">
              Open reference urea, renewable grid, or aluminum packaging assessments.
            </p>
            <a href="/examples/" className="mt-3 inline-flex items-center gap-1 text-xs font-semibold text-[var(--accent)]">
              <span>Explore Examples</span>
              <ArrowRight className="h-3.5 w-3.5" />
            </a>
          </Card>

          <Card interactive>
            <h3 className="font-[var(--font-display)] text-base font-bold">Draft with Guided Agent</h3>
            <p className="mt-1.5 text-xs text-[var(--text-secondary)]">
              Use Hybrid LCI matching or No-DB offline synthesis to assemble an editable draft.
            </p>
            <a href="/app.html?agent=1" className="mt-3 inline-flex items-center gap-1 text-xs font-semibold text-[var(--accent)]">
              <span>Open LCA Agent</span>
              <ArrowRight className="h-3.5 w-3.5" />
            </a>
          </Card>
        </motion.div>
      </section>

      <SiteFooter />
    </div>
  );
}
