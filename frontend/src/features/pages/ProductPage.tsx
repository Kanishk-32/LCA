import { ArrowRight, Bot, CheckCircle2 } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { PageHero } from "../../components/site/PageHero";
import { SiteFooter } from "../../components/site/SiteFooter";
import { revealProps } from "../../components/site/motion";
import { Badge, Button, Card } from "../../design-system";
import { ProductShowcase } from "../landing/ProductShowcase";
import { PRODUCT_MODULES } from "./pagesData";

export function ProductPage() {
  const reduced = Boolean(useReducedMotion());

  return (
    <div className="min-h-[100svh] bg-[var(--bg-app)] text-[var(--text-primary)] font-[var(--font-sans)] overflow-x-clip">
      <PageHero
        active="product"
        eyebrow="Product Architecture"
        title="Model, calculate, and inspect every environmental flow."
        description="EcoLens connects a visual node-and-boundary canvas, indexed EcoSpold v1 & openLCA databases, a 5-step Guided LCA Agent, and deterministic Leontief matrix math in one unified engineering environment."
        imageSrc="/assets/hero-supply.jpg"
        imageAlt="Connected process and supply chain operations"
        actions={
          <>
            <a href="/app.html">
              <Button variant="lime" size="lg">
                <span>Launch Workspace</span>
                <ArrowRight className="h-4 w-4" />
              </Button>
            </a>
            <a href="/app.html?agent=1">
              <Button variant="secondary" size="lg">
                <Bot className="h-4 w-4 text-[#B7E47B]" />
                <span>Try Guided LCA Agent</span>
              </Button>
            </a>
          </>
        }
        meta={
          <div className="flex flex-wrap gap-4 font-mono text-xs text-[#C6D1C8]">
            <span>Model → Data → Calculate → Understand</span>
            <span>·</span>
            <span>IPCC AR6 · EF v3.1 · ReCiPe 2016</span>
          </div>
        }
      />

      {/* Interactive Preview Strip */}
      <ProductShowcase />

      {/* Architecture Index + Deep Dive Sections */}
      <section className="mx-auto max-w-7xl px-4 py-16 sm:px-6 sm:py-20">
        <div className="grid gap-8 lg:grid-cols-12">
          <aside className="lg:col-span-3">
            <div className="sticky top-24 rounded-2xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
              <div className="font-mono text-[11px] uppercase tracking-wider text-[var(--text-muted)]">
                Platform Modules
              </div>
              <nav className="mt-3 flex flex-col gap-1.5 text-xs" aria-label="Product sections">
                {PRODUCT_MODULES.map((m) => (
                  <a
                    key={m.id}
                    href={`#${m.id}`}
                    className="rounded-lg px-2.5 py-2 text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)] transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]"
                  >
                    {m.eyebrow}
                  </a>
                ))}
              </nav>
            </div>
          </aside>

          <div className="lg:col-span-9 space-y-10">
            {PRODUCT_MODULES.map((mod) => (
              <motion.section
                key={mod.id}
                id={mod.id}
                {...revealProps(reduced)}
                className="scroll-mt-24 rounded-2xl border border-[var(--border)] bg-[var(--bg-surface)] p-6 sm:p-8"
              >
                <div className="grid gap-6 md:grid-cols-12 items-center">
                  <div className="md:col-span-7 space-y-3">
                    <Badge tone="emerald">{mod.eyebrow}</Badge>
                    <h2 className="font-[var(--font-display)] text-2xl sm:text-3xl font-extrabold tracking-tight">
                      {mod.title}
                    </h2>
                    <p className="text-xs sm:text-sm leading-relaxed text-[var(--text-secondary)]">
                      {mod.summary}
                    </p>
                    <ul className="space-y-2 pt-1 text-xs text-[var(--text-primary)] list-none p-0 m-0">
                      {mod.capabilities.map((cap) => (
                        <li key={cap} className="flex items-start gap-2">
                          <CheckCircle2 className="h-4 w-4 text-[var(--brand)] shrink-0 mt-0.5" />
                          <span>{cap}</span>
                        </li>
                      ))}
                    </ul>
                    <div className="pt-2">
                      <a href={mod.ctaHref}>
                        <Button variant="secondary" size="sm">
                          <span>{mod.ctaLabel}</span>
                          <ArrowRight className="h-3.5 w-3.5" />
                        </Button>
                      </a>
                    </div>
                  </div>
                  <div className="md:col-span-5 overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--bg-elevated)]">
                    <img
                      src={mod.image}
                      alt={mod.imageAlt}
                      loading="lazy"
                      decoding="async"
                      className="h-56 w-full object-cover"
                    />
                  </div>
                </div>
              </motion.section>
            ))}

            <Card elevated className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <h3 className="font-[var(--font-display)] text-lg font-bold">
                  Compare EcoLens side-by-side with openLCA, SimaPro &amp; Brightway
                </h3>
                <p className="mt-1 text-xs text-[var(--text-secondary)]">
                  Explore honest workflow, database, and licensing trade-offs in our comparison matrix.
                </p>
              </div>
              <a href="/why-ecolens.html">
                <Button variant="lime" size="md">
                  <span>Read Why EcoLens</span>
                  <ArrowRight className="h-4 w-4" />
                </Button>
              </a>
            </Card>
          </div>
        </div>
      </section>

      <SiteFooter />
    </div>
  );
}
