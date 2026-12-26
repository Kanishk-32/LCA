import { ArrowRight } from "lucide-react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { Button } from "../../design-system";

export interface ReelChapter {
  id: string;
  sector: string;
  headline: string;
  summary: string;
  image: string;
  imageAlt: string;
  flowLine: string;
  templateId: string;
}

export const REEL_CHAPTERS: ReelChapter[] = [
  {
    id: "ev-mobility",
    sector: "EV & Batteries",
    headline: "Electric Vehicles & Cell Supply Chains",
    summary: "Separate cathode refining (Scope 3), gigafactory power (Scope 2), and regional grid charging.",
    image: "/assets/ev-cutaway-3d.jpg",
    imageAlt: "3D electric vehicle cutaway showing battery pack and drive motors",
    flowLine: "Lithium & Cathode → Cell Assembly → Grid Charge + EOL Recovery",
    templateId: "ev_battery_cradle_to_grave",
  },
  {
    id: "renewables",
    sector: "Renewables & Grid",
    headline: "Solar, Wind & Transmission Infrastructure",
    summary: "Compare embodied PV modules and inverter hardware against regional electricity mixes.",
    image: "/assets/hero-renewable.jpg",
    imageAlt: "Solar photovoltaic array and wind turbines in hillside light",
    flowLine: "Polysilicon & Glass → Array + Substation → 1 kWh Delivered Grid Mix",
    templateId: "renewable_vs_grid_energy",
  },
  {
    id: "agrifood",
    sector: "Vertical Farming",
    headline: "Indoor Cultivation & Bio-Inputs",
    summary: "Account for LED lighting load, nutrient synthesis, water loops, and compost credits.",
    image: "/assets/reel-agriculture.jpg",
    imageAlt: "Indoor hydroponic conservatory with vertical green crop racks",
    flowLine: "NPK & Coco Coir → LED Climate Loop → 1 kg Harvested Crop",
    templateId: "granular_urea_boundaries",
  },
  {
    id: "manufacturing",
    sector: "CleanTech & Chips",
    headline: "Semiconductors, PCBs & Precision Labs",
    summary: "Combine cleanroom F-gas abatement telemetry with regional grid mixes and metal recovery.",
    image: "/assets/reel-industrial.jpg",
    imageAlt: "Cleanroom robotic optical wafer assembly line",
    flowLine: "Ultra-Pure Silicon → Lithography Fab → PCB + Gold Recovery",
    templateId: "cradle_to_gate",
  },
  {
    id: "construction",
    sector: "Mass Timber",
    headline: "Cross-Laminated Timber & Low-Carbon Structures",
    summary: "Evaluate kiln drying energy, resin adhesives, concrete foundations, and reuse credits.",
    image: "/assets/reel-construction.jpg",
    imageAlt: "Mass-timber sustainable architecture surrounded by tall evergreen pines",
    flowLine: "Timber Sawmilling → CLT Panel Press → 1 m² Structural Floor",
    templateId: "cradle_to_gate",
  },
  {
    id: "circularity",
    sector: "Circular Recovery",
    headline: "Closed-Loop Packaging & Scrap Substitution",
    summary: "Model collection, optical sorting, remelting, and negative-scaled primary metal credits.",
    image: "/assets/step-botanical-impact.jpg",
    imageAlt: "Hands nurturing emerging sprout in rich woodland soil",
    flowLine: "Scrap Collection → Optical Sort & Remelt → Virgin Credit (-kg)",
    templateId: "circular_aluminum_packaging",
  },
];

const CHAPTER_DURATION_MS = 5500;

export function UseCaseCinemaReel() {
  const reduced = Boolean(useReducedMotion());
  const [idx, setIdx] = useState(0);
  const [inView, setInView] = useState(true);
  const [tabHidden, setTabHidden] = useState(false);

  const sectionRef = useRef<HTMLElement | null>(null);
  const preloadedRef = useRef(false);

  useEffect(() => {
    const el = sectionRef.current;
    if (!el || typeof IntersectionObserver === "undefined") return;
    const io = new IntersectionObserver(
      (entries) => {
        setInView(Boolean(entries[0]?.isIntersecting));
      },
      { threshold: 0.15 },
    );
    io.observe(el);
    return () => io.disconnect();
  }, []);

  useEffect(() => {
    const onVisibility = () => setTabHidden(document.hidden);
    onVisibility();
    document.addEventListener("visibilitychange", onVisibility);
    return () => document.removeEventListener("visibilitychange", onVisibility);
  }, []);

  // Lazy-preload sector images only once the showcase approaches the viewport (prevents initial-load decode contention)
  useEffect(() => {
    const el = sectionRef.current;
    if (!el || typeof IntersectionObserver === "undefined") return;
    const io = new IntersectionObserver(
      (entries) => {
        if (entries[0]?.isIntersecting && !preloadedRef.current) {
          preloadedRef.current = true;
          for (const chap of REEL_CHAPTERS) {
            const pre = new Image();
            pre.src = chap.image;
          }
          io.disconnect();
        }
      },
      { rootMargin: "400px" },
    );
    io.observe(el);
    return () => io.disconnect();
  }, []);

  // Gentle auto-advance across sector showcase without any progress bar clutter
  useEffect(() => {
    if (reduced || !inView || tabHidden) return;
    const timer = window.setTimeout(() => {
      setIdx((cur) => (cur + 1) % REEL_CHAPTERS.length);
    }, CHAPTER_DURATION_MS);
    return () => window.clearTimeout(timer);
  }, [idx, reduced, inView, tabHidden]);

  const current = REEL_CHAPTERS[idx];

  return (
    <section
      ref={sectionRef}
      id="use-case-reel"
      className="bg-[var(--bg-subtle)] py-20 px-4 sm:px-6 text-[var(--text-primary)] border-t border-[var(--border)]"
    >
      <div className="mx-auto max-w-6xl space-y-6">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div className="space-y-1.5">
            <div className="font-mono text-xs uppercase tracking-widest text-[var(--brand)] dark:text-[#B7E47B]">
              LCA Across Any Industry
            </div>
            <h2 className="font-[var(--font-display)] text-3xl font-extrabold tracking-tight sm:text-4xl">
              From mobility to farming, see every sector connect.
            </h2>
          </div>

          <a href={`/app.html?template=${encodeURIComponent(current.templateId)}`}>
            <Button variant="lime" size="sm">
              <span>Open Sector Model</span>
              <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          </a>
        </div>

        {/* Crystal-Clear Edge-to-Edge Widescreen Frame with True Concurrent Crossfade */}
        <div className="relative aspect-[16/9] sm:aspect-[21/9] w-full overflow-hidden rounded-3xl border border-[var(--border-strong)] bg-[#080B09] shadow-2xl">
          <AnimatePresence initial={false}>
            <motion.img
              key={current.id}
              src={current.image}
              srcSet={`${current.image.replace(/\.jpg$/, "-640.jpg")} 640w, ${current.image} 1280w`}
              sizes="(max-width: 1024px) 100vw, 1200px"
              alt={current.imageAlt}
              initial={reduced ? false : { opacity: 0, scale: 1.02 }}
              animate={reduced ? { opacity: 1 } : { opacity: 1, scale: 1.06 }}
              exit={reduced ? undefined : { opacity: 0, transition: { duration: 0.35, ease: "easeInOut" } }}
              transition={{
                opacity: { duration: 0.42, ease: [0.22, 1, 0.36, 1] },
                scale: { duration: 5.5, ease: "linear" },
              }}
              decoding="async"
              loading="lazy"
              className="absolute inset-0 h-full w-full object-cover brightness-[1.05] contrast-[1.04]"
            />
          </AnimatePresence>

          {/* Subtle gradient strictly at bottom third so upper/center image stays sharp & natural */}
          <div
            className="pointer-events-none absolute inset-x-0 bottom-0 h-44"
            style={{
              background:
                "linear-gradient(to top, rgba(5,9,7,0.88) 0%, rgba(5,9,7,0.48) 55%, transparent 100%)",
            }}
          />

          <div className="pointer-events-none absolute inset-x-5 bottom-5 z-10 sm:inset-x-8 sm:bottom-6 space-y-2 text-[#F3F5EF]">
            <div className="flex flex-wrap items-center gap-3 font-mono text-[11px] text-[#B7E47B]">
              <span>0{idx + 1} / 0{REEL_CHAPTERS.length} · {current.sector}</span>
              <span className="hidden sm:inline text-white/40">·</span>
              <span className="hidden sm:inline text-[#DCE5D9]">{current.flowLine}</span>
            </div>
            <h3 className="font-[var(--font-display)] text-2xl sm:text-3xl font-extrabold">
              {current.headline}
            </h3>
            <p className="max-w-2xl text-xs sm:text-sm text-[#DCE5D9]">{current.summary}</p>
          </div>
        </div>

        {/* Clean Sector Selector Pills */}
        <div className="flex flex-wrap items-center justify-center gap-2 pt-1">
          {REEL_CHAPTERS.map((chap, i) => {
            const active = i === idx;
            return (
              <button
                key={chap.id}
                type="button"
                onClick={() => setIdx(i)}
                className={`rounded-full px-4 py-1.5 text-xs font-medium transition cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)] ${
                  active
                    ? "bg-[var(--brand)] text-[var(--brand-contrast)] font-semibold shadow-sm"
                    : "border border-[var(--border)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }`}
              >
                {chap.sector}
              </button>
            );
          })}
        </div>
      </div>
    </section>
  );
}
