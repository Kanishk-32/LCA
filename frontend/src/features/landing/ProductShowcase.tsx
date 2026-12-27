import {
  ArrowRight,
  BarChart3,
  CheckCircle2,
  Cpu,
  Play,
  RotateCcw,
} from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { useState } from "react";
import { CANOPY_EASE, revealProps } from "../../components/site/motion";
import { Badge } from "../../design-system";

export function HeroWorkspacePreview() {
  const reduced = Boolean(useReducedMotion());

  return (
    <motion.div
      initial={reduced ? false : { opacity: 0, y: 18, scale: 0.98 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ duration: 0.55, delay: 0.16, ease: CANOPY_EASE }}
      className="relative rounded-2xl border border-[rgba(190,215,190,0.22)] bg-[#101A14]/96 p-4 shadow-[0_18px_48px_rgba(8,11,9,0.55)]"
    >
      <div className="flex items-center justify-between border-b border-white/10 pb-2.5 text-[11px] text-[#A7B2A6]">
        <div className="flex items-center gap-2">
          <span className="h-2 w-2 rounded-full bg-[#B7E47B]" />
          <span className="font-mono font-semibold text-[#F3F5EF]">Cradle-to-Gate Workspace</span>
        </div>
        <span className="rounded-full border border-[rgba(183,228,123,0.3)] bg-[rgba(30,117,80,0.28)] px-2 py-0.5 font-mono text-[10px] text-[#B7E47B]">
          s = A⁻¹f Ready
        </span>
      </div>

      {/* Connected Mini Lifecycle SVG */}
      <div className="mt-3 rounded-xl border border-white/10 bg-[#080B09]/85 p-3">
        <svg
          viewBox="0 0 420 175"
          className="w-full h-auto"
          role="img"
          aria-label="Preview of EcoLens visual lifecycle canvas"
        >
          <defs>
            <marker id="hero-pv-em" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto">
              <path d="M 0 1 L 10 5 L 0 9 z" fill="#34d399" />
            </marker>
            <marker id="hero-pv-en" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto">
              <path d="M 0 1 L 10 5 L 0 9 z" fill="#fbbf24" />
            </marker>
            <marker id="hero-pv-pr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto">
              <path d="M 0 1 L 10 5 L 0 9 z" fill="#60a5fa" />
            </marker>
            <marker id="hero-pv-rs" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto">
              <path d="M 0 1 L 10 5 L 0 9 z" fill="#fb7185" />
            </marker>
          </defs>

          {/* Dashed foreground boundary */}
          <rect
            x="148"
            y="14"
            width="132"
            height="145"
            rx="12"
            fill="rgba(30,117,80,0.08)"
            stroke="rgba(183,228,123,0.32)"
            strokeDasharray="4 3"
            strokeWidth="1.1"
          />
          <text x="156" y="29" fill="#B7E47B" fontSize="8.5" fontFamily="monospace">
            Foreground Boundary
          </text>

          {/* Animated or static flow lines */}
          <motion.path
            d="M 114 48 C 132 48, 138 78, 160 78"
            fill="none"
            stroke="#34d399"
            strokeWidth="2"
            markerEnd="url(#hero-pv-em)"
            initial={reduced ? false : { pathLength: 0 }}
            animate={{ pathLength: 1 }}
            transition={{ duration: 0.65, delay: 0.25 }}
          />
          <motion.path
            d="M 114 126 C 132 126, 138 96, 160 96"
            fill="none"
            stroke="#fbbf24"
            strokeWidth="2"
            markerEnd="url(#hero-pv-en)"
            initial={reduced ? false : { pathLength: 0 }}
            animate={{ pathLength: 1 }}
            transition={{ duration: 0.65, delay: 0.35 }}
          />
          <motion.path
            d="M 268 84 L 304 52"
            fill="none"
            stroke="#60a5fa"
            strokeWidth="2"
            markerEnd="url(#hero-pv-pr)"
            initial={reduced ? false : { pathLength: 0 }}
            animate={{ pathLength: 1 }}
            transition={{ duration: 0.65, delay: 0.45 }}
          />
          <motion.path
            d="M 268 96 L 304 128"
            fill="none"
            stroke="#fb7185"
            strokeWidth="2"
            markerEnd="url(#hero-pv-rs)"
            initial={reduced ? false : { pathLength: 0 }}
            animate={{ pathLength: 1 }}
            transition={{ duration: 0.65, delay: 0.52 }}
          />

          {/* Nodes */}
          <g transform="translate(10, 26)">
            <rect width="102" height="44" rx="9" fill="#17271D" stroke="#34d399" strokeWidth="1.2" />
            <text x="10" y="19" fill="#34d399" fontSize="8" fontWeight="700">MATERIAL</text>
            <text x="10" y="34" fill="#F3F5EF" fontSize="10" fontWeight="600">Feedstock</text>
          </g>

          <g transform="translate(10, 104)">
            <rect width="102" height="44" rx="9" fill="#17271D" stroke="#fbbf24" strokeWidth="1.2" />
            <text x="10" y="19" fill="#fbbf24" fontSize="8" fontWeight="700">ENERGY</text>
            <text x="10" y="34" fill="#F3F5EF" fontSize="10" fontWeight="600">Grid Power</text>
          </g>

          <g transform="translate(162, 60)">
            <rect width="106" height="54" rx="10" fill="#1E7550" stroke="#B7E47B" strokeWidth="1.5" />
            <text x="10" y="20" fill="#B7E47B" fontSize="8" fontWeight="700">PROCESS</text>
            <text x="10" y="36" fill="#F3F5EF" fontSize="10.5" fontWeight="700">Manufacturing</text>
            <text x="10" y="47" fill="#dce5d9" fontSize="8" fontFamily="monospace">unit balance ok</text>
          </g>

          <g transform="translate(306, 28)">
            <rect width="104" height="44" rx="9" fill="#17271D" stroke="#60a5fa" strokeWidth="1.2" />
            <text x="10" y="19" fill="#60a5fa" fontSize="8" fontWeight="700">PRODUCT (FU)</text>
            <text x="10" y="34" fill="#F3F5EF" fontSize="10" fontWeight="600">1 kg Output</text>
          </g>

          <g transform="translate(306, 106)">
            <rect width="104" height="44" rx="9" fill="#17271D" stroke="#fb7185" strokeWidth="1.2" />
            <text x="10" y="19" fill="#fb7185" fontSize="8" fontWeight="700">BIOSPHERE</text>
            <text x="10" y="34" fill="#F3F5EF" fontSize="10" fontWeight="600">Scope 1–3 Impact</text>
          </g>
        </svg>
      </div>

      <div className="mt-3 grid grid-cols-3 gap-2 text-[11px]">
        <div className="rounded-lg border border-white/10 bg-[#17271D]/70 px-2.5 py-2">
          <div className="text-[10px] text-[#A7B2A6]">Catalog</div>
          <div className="font-mono font-semibold text-[#F3F5EF]">40k+ processes</div>
        </div>
        <div className="rounded-lg border border-white/10 bg-[#17271D]/70 px-2.5 py-2">
          <div className="text-[10px] text-[#A7B2A6]">LCIA Methods</div>
          <div className="font-mono font-semibold text-[#F3F5EF]">24 built-in</div>
        </div>
        <div className="rounded-lg border border-white/10 bg-[#17271D]/70 px-2.5 py-2">
          <div className="text-[10px] text-[#A7B2A6]">QA Gates</div>
          <div className="font-mono font-semibold text-[#B7E47B]">Pint + Matrix</div>
        </div>
      </div>
    </motion.div>
  );
}

type DemoStage = 1 | 2 | 3 | 4;

const DEMO_NODES: Record<
  "feedstock" | "power" | "process" | "product" | "emissions",
  {
    name: string;
    type: string;
    stage: string;
    scope: string;
    source: string;
    summary: string;
  }
> = {
  feedstock: {
    name: "Primary Raw Feedstock",
    type: "Source (Material)",
    stage: "cradle",
    scope: "Scope 3 · Upstream",
    source: "Linked openLCA / BAFU dataset",
    summary: "Provides material mass input linked upstream per reference unit.",
  },
  power: {
    name: "Regional Electricity Supply",
    type: "Source (Energy)",
    stage: "cradle",
    scope: "Scope 2 · Purchased Energy",
    source: "Regional electricity grid table",
    summary: "Converts kWh or MJ inputs directly to MJ balance & regional grid intensity.",
  },
  process: {
    name: "Core Processing Operation",
    type: "Process (Foreground)",
    stage: "gate",
    scope: "Scope 1 · Direct On-Site",
    source: "Site-specific measurement",
    summary: "Scales technosphere requirements against the functional unit demand.",
  },
  product: {
    name: "Finished Product (Functional Unit)",
    type: "Product Reference",
    stage: "gate",
    scope: "Demand Vector f",
    source: "Functional unit target",
    summary: "Defines the quantified system output used to normalize all upstream flows.",
  },
  emissions: {
    name: "Direct Air & Waste Emissions",
    type: "Environment / Biosphere",
    stage: "gate",
    scope: "Scope 1 · Elementary Output",
    source: "Characterization matrix C",
    summary: "Mapped to IPCC AR6, EF v3.1, and ReCiPe 2016 impact factors.",
  },
};

export function ProductShowcase() {
  const reduced = Boolean(useReducedMotion());
  const [step, setStep] = useState<DemoStage>(4);
  const [selectedNode, setSelectedNode] =
    useState<keyof typeof DEMO_NODES>("process");

  const inspector = DEMO_NODES[selectedNode];

  return (
    <section
      id="product-demo"
      className="border-y border-[var(--border)] bg-[var(--bg-surface)] py-20 px-4 sm:px-6 text-[var(--text-primary)]"
    >
      <div className="mx-auto max-w-7xl space-y-8">
        <motion.div
          {...revealProps(reduced)}
          className="flex flex-wrap items-end justify-between gap-4"
        >
          <div className="max-w-2xl space-y-2">
            <Badge tone="emerald">Interactive Product Showcase</Badge>
            <h2 className="font-[var(--font-display)] text-3xl font-extrabold tracking-tight sm:text-4xl">
              A complete lifecycle. One connected view.
            </h2>
            <p className="text-sm leading-relaxed text-[var(--text-secondary)]">
              Walk through how EcoLens connects graph topology, edge properties, and matrix solve inside one workspace—click any node or step the sequence below.
            </p>
          </div>

          <div
            className="flex flex-wrap items-center gap-2"
            role="tablist"
            aria-label="Product showcase steps"
            onKeyDown={(e) => {
              if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
              e.preventDefault();
              const delta = e.key === "ArrowRight" ? 1 : -1;
              const next = (((step - 1 + delta + 4) % 4) + 1) as DemoStage;
              setStep(next);
              if (next === 1) setSelectedNode("feedstock");
              if (next === 2) setSelectedNode("process");
              if (next === 3) setSelectedNode("product");
              if (next === 4) setSelectedNode("emissions");
              const tabs = e.currentTarget.querySelectorAll<HTMLButtonElement>('[role="tab"]');
              tabs[next - 1]?.focus();
            }}
          >
            <span className="font-mono text-xs text-[var(--text-muted)] mr-1">
              0{step} / 04
            </span>
            {([1, 2, 3, 4] as DemoStage[]).map((s) => (
              <button
                key={s}
                type="button"
                role="tab"
                aria-selected={step === s}
                tabIndex={step === s ? 0 : -1}
                onClick={() => {
                  setStep(s);
                  if (s === 1) setSelectedNode("feedstock");
                  if (s === 2) setSelectedNode("process");
                  if (s === 3) setSelectedNode("product");
                  if (s === 4) setSelectedNode("emissions");
                }}
                className={`whitespace-nowrap rounded-xl border px-3 py-1.5 text-xs font-semibold transition-[background-color,border-color,color,transform] duration-[var(--motion-fast)] active:translate-y-px cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)] ${
                  step === s
                    ? "border-[var(--brand)] bg-[var(--brand-soft)] text-[var(--text-primary)]"
                    : "border-[var(--border)] bg-[var(--bg-elevated)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }`}
              >
                {s === 1
                  ? "1. Nodes"
                  : s === 2
                    ? "2. Flows"
                    : s === 3
                      ? "3. Inspector"
                      : "4. Matrix Result"}
              </button>
            ))}
            <button
              type="button"
              onClick={() => {
                setStep((cur) => (cur === 4 ? 1 : ((cur + 1) as DemoStage)));
              }}
              className="inline-flex whitespace-nowrap items-center gap-1 rounded-xl border border-[var(--border)] bg-[var(--bg-app)] px-3 py-1.5 text-xs font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)] active:translate-y-px transition-[background-color,border-color,color,transform] duration-[var(--motion-fast)] cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]"
              title="Advance preview step"
            >
              {step === 4 ? <RotateCcw className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
              <span>{step === 4 ? "Replay" : "Next"}</span>
            </button>
          </div>
        </motion.div>

        {/* Realistic Representative Workspace Mockup */}
        <motion.div
          {...revealProps(reduced, 0.08)}
          className="overflow-hidden rounded-2xl border border-[var(--border-strong)] bg-[#080B09] text-[#F3F5EF] shadow-2xl"
        >
          {/* Compact Project Toolbar */}
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/10 bg-[#101A14] px-4 py-2.5 text-xs">
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1.5 font-semibold text-[#F3F5EF]">
                <Cpu className="h-3.5 w-3.5 text-[#B7E47B]" />
                Representative Cradle-to-Gate Study
              </span>
              <span className="rounded-full border border-white/15 bg-[#17271D] px-2.5 py-0.5 font-mono text-[11px] text-[#B7E47B]">
                Scope: Cradle-to-Gate
              </span>
              <span className="rounded-full border border-white/15 bg-[#17271D] px-2.5 py-0.5 font-mono text-[11px] text-[#A7B2A6]">
                Method: EF v3.1 / IPCC AR6
              </span>
            </div>
            <div className="flex items-center gap-2">
              <span className="inline-flex items-center gap-1 text-[11px] text-[#34d399]">
                <CheckCircle2 className="h-3.5 w-3.5" />
                Checks Ready
              </span>
              <a
                href="/app.html?blueprint=cradle_to_gate"
                className="inline-flex items-center gap-1 rounded-lg bg-[#1E7550] px-3 py-1 text-xs font-semibold text-[#F3F5EF] hover:bg-[#248a5f]"
              >
                <span>Open Real Workspace</span>
                <ArrowRight className="h-3 w-3" />
              </a>
            </div>
          </div>

          {/* Canvas + Contextual Inspector Split */}
          <div className="grid lg:grid-cols-12">
            <div className="lg:col-span-8 p-5 border-b lg:border-b-0 lg:border-r border-white/10 bg-[radial-gradient(circle_at_1px_1px,rgba(190,215,190,0.12)_1px,transparent_0)] [background-size:20px_20px]">
              <div className="grid gap-3 sm:grid-cols-3 items-center">
                {/* Upstream Column */}
                <div className="space-y-3">
                  {(["feedstock", "power"] as const).map((key) => (
                    <button
                      key={key}
                      type="button"
                      onClick={() => {
                        setSelectedNode(key);
                        setStep(3);
                      }}
                      className={`w-full rounded-xl border p-3 text-left transition cursor-pointer ${
                        selectedNode === key
                          ? "border-[#B7E47B] bg-[#20372A]"
                          : "border-white/15 bg-[#101A14]/95 hover:border-[#B7E47B]/60"
                      }`}
                    >
                      <div className="flex items-center justify-between text-[10px] font-bold uppercase tracking-wider">
                        <span className={key === "feedstock" ? "text-[#34d399]" : "text-[#fbbf24]"}>
                          {key === "feedstock" ? "● Material" : "● Energy"}
                        </span>
                        <span className="font-mono text-[#A7B2A6]">cradle</span>
                      </div>
                      <div className="mt-1 text-xs font-semibold text-[#F3F5EF]">
                        {DEMO_NODES[key].name}
                      </div>
                      {step >= 2 && (
                        <div className="mt-1.5 font-mono text-[10px] text-[#A7B2A6]">
                          Flow → {key === "feedstock" ? "kg" : "kWh"} (auto-converted)
                        </div>
                      )}
                    </button>
                  ))}
                </div>

                {/* Foreground Process Column */}
                <div className="flex flex-col items-center gap-2 rounded-2xl border border-dashed border-[#B7E47B]/40 bg-[#1E7550]/10 p-3">
                  <span className="self-start font-mono text-[10px] text-[#B7E47B]">
                    Foreground System
                  </span>
                  <button
                    type="button"
                    onClick={() => {
                      setSelectedNode("process");
                      setStep(3);
                    }}
                    className={`w-full rounded-xl border p-3.5 text-left transition cursor-pointer ${
                      selectedNode === "process"
                        ? "border-[#B7E47B] bg-[#1E7550]/45"
                        : "border-white/20 bg-[#17271D]"
                    }`}
                  >
                    <div className="text-[10px] font-bold uppercase tracking-wider text-[#B7E47B]">
                      ⚙ Process Node
                    </div>
                    <div className="mt-1 text-xs font-bold text-[#F3F5EF]">
                      {DEMO_NODES.process.name}
                    </div>
                    <div className="mt-1.5 font-mono text-[10px] text-[#dce5d9]">
                      Mass balance checked
                    </div>
                  </button>
                </div>

                {/* Output & Biosphere Column */}
                <div className="space-y-3">
                  {(["product", "emissions"] as const).map((key) => (
                    <button
                      key={key}
                      type="button"
                      onClick={() => {
                        setSelectedNode(key);
                        setStep(key === "emissions" ? 4 : 3);
                      }}
                      className={`w-full rounded-xl border p-3 text-left transition cursor-pointer ${
                        selectedNode === key
                          ? "border-[#B7E47B] bg-[#20372A]"
                          : "border-white/15 bg-[#101A14]/95 hover:border-[#B7E47B]/60"
                      }`}
                    >
                      <div className="flex items-center justify-between text-[10px] font-bold uppercase tracking-wider">
                        <span className={key === "product" ? "text-[#60a5fa]" : "text-[#fb7185]"}>
                          {key === "product" ? "⚑ Functional Unit" : "☁ Biosphere"}
                        </span>
                        <span className="font-mono text-[#A7B2A6]">gate</span>
                      </div>
                      <div className="mt-1 text-xs font-semibold text-[#F3F5EF]">
                        {DEMO_NODES[key].name}
                      </div>
                    </button>
                  ))}
                </div>
              </div>

              {/* Legend */}
              <div className="mt-4 flex flex-wrap items-center gap-4 border-t border-white/10 pt-3 text-[11px] text-[#A7B2A6]">
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2 w-2 rounded-full bg-[#34d399]" /> Material
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2 w-2 rounded-full bg-[#fbbf24]" /> Energy
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2 w-2 rounded-full bg-[#60a5fa]" /> Product
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2 w-2 rounded-full bg-[#fb7185]" /> Emissions
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2 w-2 rounded-full bg-[#B7E47B]" /> Avoided Credit
                </span>
              </div>
            </div>

            {/* Right: Contextual Inspector + Result Summary Preview */}
            <div className="lg:col-span-4 bg-[#101A14] p-5 flex flex-col justify-between gap-4">
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-bold uppercase tracking-wider text-[#A7B2A6]">
                    Contextual Inspector
                  </span>
                  <span className="rounded-md border border-white/15 bg-[#17271D] px-2 py-0.5 font-mono text-[10px] text-[#B7E47B]">
                    {inspector.stage}
                  </span>
                </div>
                <div className="rounded-xl border border-white/10 bg-[#080B09]/70 p-3.5 space-y-2">
                  <div className="text-xs font-bold text-[#F3F5EF]">{inspector.name}</div>
                  <div className="grid grid-cols-2 gap-2 text-[11px]">
                    <div>
                      <span className="text-[#7c8b7d]">Type:</span>{" "}
                      <span className="text-[#F3F5EF]">{inspector.type}</span>
                    </div>
                    <div>
                      <span className="text-[#7c8b7d]">Scope:</span>{" "}
                      <span className="text-[#F3F5EF]">{inspector.scope}</span>
                    </div>
                  </div>
                  <div className="text-[11px] text-[#A7B2A6]">{inspector.summary}</div>
                  <div className="pt-1 font-mono text-[10px] text-[#B7E47B]">
                    Provenance: {inspector.source}
                  </div>
                </div>
              </div>

              {/* Matrix Solve Preview */}
              <div
                className={`rounded-xl border p-3.5 transition-opacity ${
                  step >= 4
                    ? "border-[rgba(183,228,123,0.34)] bg-[#17271D]"
                    : "border-white/10 bg-[#101A14] opacity-55"
                }`}
              >
                <div className="flex items-center justify-between text-[11px] font-semibold text-[#B7E47B]">
                  <span className="inline-flex items-center gap-1.5">
                    <BarChart3 className="h-3.5 w-3.5" />
                    Matrix Solve Output
                  </span>
                  <span className="font-mono">h = C · (B · A⁻¹f)</span>
                </div>
                <div className="mt-2 grid grid-cols-3 gap-1.5 font-mono text-[10px] text-[#dce5d9]">
                  <div className="rounded bg-[#080B09]/70 px-2 py-1.5 text-center">Scope 1</div>
                  <div className="rounded bg-[#080B09]/70 px-2 py-1.5 text-center">Scope 2</div>
                  <div className="rounded bg-[#080B09]/70 px-2 py-1.5 text-center">Scope 3</div>
                </div>
                <div className="mt-2 flex items-center justify-between text-[11px]">
                  <span className="text-[#A7B2A6]">Illustrative preview only</span>
                  <a
                    href="/app.html"
                    className="font-semibold text-[#B7E47B] hover:underline"
                  >
                    Explore the visual workspace →
                  </a>
                </div>
              </div>
            </div>
          </div>
        </motion.div>
      </div>
    </section>
  );
}
