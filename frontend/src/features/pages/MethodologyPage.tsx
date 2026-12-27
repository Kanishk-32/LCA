import { ArrowRight, CheckCircle2, FileSpreadsheet, ShieldCheck } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { PageHero } from "../../components/site/PageHero";
import { SiteFooter } from "../../components/site/SiteFooter";
import { revealProps } from "../../components/site/motion";
import { Badge, Button, Card } from "../../design-system";

export function MethodologyPage() {
  const reduced = Boolean(useReducedMotion());

  return (
    <div className="min-h-[100svh] bg-[var(--bg-app)] text-[var(--text-primary)] font-[var(--font-sans)] overflow-x-clip">
      <PageHero
        active="resources"
        eyebrow="Scientific Methodology"
        title="Transparent ISO-aligned matrix math with zero black-box shortcuts."
        description="Inspect the exact linear algebra, Pint physical unit reconciliation, Scope 1/2/3 attribution rules, LCIA methods, and uncertainty handling inside the EcoLens calculation kernel."
        imageSrc="/assets/canopy-hydrology.jpg"
        imageAlt="Forest watershed representing mass and energy accounting"
        actions={
          <>
            <a href="/app.html?template=granular_urea_boundaries">
              <Button variant="lime" size="lg">
                <span>Inspect Matrix Proof in Editor</span>
                <ArrowRight className="h-4 w-4" />
              </Button>
            </a>
            <a href="/learn/">
              <Button variant="secondary" size="lg">Browse LCA Glossary</Button>
            </a>
          </>
        }
      />

      <section className="mx-auto max-w-7xl px-4 py-16 sm:px-6 sm:py-20 space-y-8">
        <motion.div {...revealProps(reduced)} className="grid gap-6 lg:grid-cols-3">
          <Card>
            <Badge tone="emerald">01 · Technosphere &amp; Scaling</Badge>
            <h2 className="mt-3 font-[var(--font-display)] text-lg font-bold">
              Leontief Matrix Inversion
            </h2>
            <p className="mt-2 text-xs leading-relaxed text-[var(--text-secondary)]">
              Processes and product flows compile into square technology matrix{" "}
              <code className="font-mono text-[var(--text-primary)]">A</code>, where columns
              represent unit activities and diagonal entries encode reference outputs. Solving{" "}
              <code className="font-mono text-[var(--text-primary)]">s = A⁻¹f</code> yields exact
              scaling factors per demand vector{" "}
              <code className="font-mono text-[var(--text-primary)]">f</code>.
            </p>
          </Card>

          <Card>
            <Badge tone="lime">02 · Inventory &amp; Impacts</Badge>
            <h2 className="mt-3 font-[var(--font-display)] text-lg font-bold">
              Elementary &amp; LCIA Steps
            </h2>
            <p className="mt-2 text-xs leading-relaxed text-[var(--text-secondary)]">
              Biosphere interventions multiply by scaling factors via{" "}
              <code className="font-mono text-[var(--text-primary)]">g = B · s</code>, then
              characterization factors compute impact category totals{" "}
              <code className="font-mono text-[var(--text-primary)]">h = C · g</code> across built-in
              IPCC AR6 GWP100, EF v3.1 (10 of 16 categories shipped), and ReCiPe 2016 methods.
            </p>
          </Card>

          <Card>
            <Badge tone="blue">03 · Attribution &amp; QA</Badge>
            <h2 className="mt-3 font-[var(--font-display)] text-lg font-bold">
              Scopes, Units &amp; Balance
            </h2>
            <p className="mt-2 text-xs leading-relaxed text-[var(--text-secondary)]">
              Boundary placement drives Scope 1 (foreground emissions), Scope 2 (purchased energy
              suppliers), and Scope 3 (upstream supply &amp; background chains). Pint converts compatible
              physical dimensions and flags mismatches or unbalanced nodes prior to reporting.
            </p>
          </Card>
        </motion.div>

        <motion.div {...revealProps(reduced, 0.08)} className="grid gap-6 md:grid-cols-2">
          <Card>
            <div className="flex items-center gap-2">
              <FileSpreadsheet className="h-4 w-4 text-[var(--material)]" />
              <h3 className="font-[var(--font-display)] text-base font-bold">
                Supported Formats &amp; Portability
              </h3>
            </div>
            <ul className="mt-3 space-y-2 text-xs text-[var(--text-secondary)] list-none p-0 m-0">
              <li className="flex items-start gap-2">
                <CheckCircle2 className="h-4 w-4 text-[var(--brand)] shrink-0 mt-0.5" />
                <span>Import EcoSpold v1 XML archives, openLCA JSON-LD / ZIP packs, CSV/Excel tables.</span>
              </li>
              <li className="flex items-start gap-2">
                <CheckCircle2 className="h-4 w-4 text-[var(--brand)] shrink-0 mt-0.5" />
                <span>Export complete EcoLens project JSON, openLCA JSON-LD archives, or CSV breakdowns.</span>
              </li>
              <li className="flex items-start gap-2">
                <CheckCircle2 className="h-4 w-4 text-[var(--brand)] shrink-0 mt-0.5" />
                <span>Cross-checked in CI against closed-form matrix math and Brightway (bw2calc), with openLCA 2.x JSON-LD export scripts.</span>
              </li>
            </ul>
          </Card>

          <Card>
            <div className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-[var(--accent)]" />
              <h3 className="font-[var(--font-display)] text-base font-bold">
                Honest Boundaries &amp; Licensing Scope
              </h3>
            </div>
            <p className="mt-3 text-xs leading-relaxed text-[var(--text-secondary)]">
              EcoLens software is open source under the OSI-approved{" "}
              <code className="font-mono text-[var(--text-primary)]">Apache-2.0</code> license
              (free for personal, research, academic, and commercial modeling). Proprietary third-party
              LCI databases keep their own publisher licenses, and current macOS/Windows desktop builds
              rely on SHA-256 checksums without commercial Apple/Microsoft Authenticode signatures.
            </p>
          </Card>
        </motion.div>
      </section>

      <SiteFooter />
    </div>
  );
}
