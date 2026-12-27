import { ArrowRight, BookOpen, Search } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { useEffect, useMemo, useState } from "react";
import { requestJson } from "../../api/client";
import { PageHero } from "../../components/site/PageHero";
import { SiteFooter } from "../../components/site/SiteFooter";
import { revealProps } from "../../components/site/motion";
import { Badge, Button, Card } from "../../design-system";
import { LEARN_GUIDES } from "./pagesData";

interface GlossaryEntry {
  term: string;
  meaning: string;
  mapping: string;
}

export function LearnPage() {
  const reduced = Boolean(useReducedMotion());
  const [terms, setTerms] = useState<GlossaryEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");

  useEffect(() => {
    let cancelled = false;
    requestJson<GlossaryEntry[]>("/api/docs/glossary")
      .then((res) => {
        if (!cancelled) setTerms(res || []);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Failed to load glossary");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const filteredTerms = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return terms;
    return terms.filter((t) =>
      `${t.term} ${t.meaning} ${t.mapping}`.toLowerCase().includes(q),
    );
  }, [terms, query]);

  return (
    <div className="min-h-[100svh] bg-[var(--bg-app)] text-[var(--text-primary)] font-[var(--font-sans)] overflow-x-clip">
      <PageHero
        active="resources"
        eyebrow="Learn & Glossary"
        title="Learn Life Cycle Assessment without terminology walls."
        description="Search live EcoLens glossary definitions mapped directly to canvas nodes, edges, boundaries, and matrix terms—plus concise modeling guides for Scope 1–3 boundaries and avoided-burden math."
        imageSrc="/assets/hero-forest.jpg"
        imageAlt="Forest landscape representing ecological literacy"
        actions={
          <a href="/methodology/">
            <Button variant="secondary" size="lg">
              <span>Inspect Mathematical Methodology</span>
              <ArrowRight className="h-4 w-4" />
            </Button>
          </a>
        }
      />

      <section className="mx-auto max-w-7xl px-4 py-16 sm:px-6 sm:py-20 space-y-12">
        {/* Core Guides */}
        <motion.div {...revealProps(reduced)}>
          <Badge tone="emerald">Modeling Fundamentals</Badge>
          <h2 className="mt-3 font-[var(--font-display)] text-2xl sm:text-3xl font-extrabold">
            Four essential practices before running your first solve
          </h2>
          <div className="mt-6 grid gap-4 md:grid-cols-2">
            {LEARN_GUIDES.map((g) => (
              <Card key={g.title}>
                <div className="flex items-center justify-between gap-2">
                  <Badge tone="neutral">{g.tag}</Badge>
                  <BookOpen className="h-4 w-4 text-[var(--brand)]" />
                </div>
                <h3 className="mt-3 font-[var(--font-display)] text-base font-bold">{g.title}</h3>
                <p className="mt-1.5 text-xs leading-relaxed text-[var(--text-secondary)]">
                  {g.summary}
                </p>
              </Card>
            ))}
          </div>
        </motion.div>

        {/* Live Searchable Glossary */}
        <motion.div {...revealProps(reduced, 0.08)}>
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <Badge tone="emerald">Live Matrix Dictionary</Badge>
              <h2 className="mt-2 font-[var(--font-display)] text-2xl font-extrabold">
                LCA &amp; EcoLens Glossary
              </h2>
            </div>

            <div className="relative w-full sm:w-80">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-muted)]" />
              <input
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search terms (e.g. Functional Unit, Scope, Allocation)..."
                aria-label="Search glossary terms"
                className="w-full rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] py-2 pl-9 pr-3 text-xs text-[var(--text-primary)] focus:border-[var(--accent)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]"
              />
            </div>
          </div>

          {loading && (
            <div className="mt-6 text-xs text-[var(--text-secondary)]">Loading glossary terms...</div>
          )}
          {error && (
            <div role="alert" className="mt-6 rounded-xl border border-[var(--err)]/40 bg-[var(--err-soft)] p-4 text-xs text-[var(--flow-emission)]">
              <strong>Error:</strong> {error}
            </div>
          )}

          <div className="mt-6 grid gap-4 md:grid-cols-2">
            {filteredTerms.map((item) => (
              <Card key={item.term}>
                <h3 className="font-[var(--font-display)] text-sm font-bold text-[var(--accent)]">
                  {item.term}
                </h3>
                <p className="mt-1.5 text-xs leading-relaxed text-[var(--text-secondary)]">
                  {item.meaning}
                </p>
                {item.mapping && (
                  <div className="mt-2.5 rounded-lg border border-[var(--border)] bg-[var(--bg-elevated)] px-2.5 py-1.5 font-mono text-[11px] text-[var(--text-muted)]">
                    In EcoLens: {item.mapping}
                  </div>
                )}
              </Card>
            ))}
          </div>
        </motion.div>
      </section>

      <SiteFooter />
    </div>
  );
}
