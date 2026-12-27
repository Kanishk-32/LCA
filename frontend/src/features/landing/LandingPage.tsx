import {
  ArrowRight,
  Bot,
  CornerDownLeft,
  Download,
  Eye,
  Layers,
  ShieldAlert,
  Sparkles,
  X,
} from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { type FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { fetchAppConfig, requestJson } from "../../api/client";
import type { AppConfig, ProjectDiagram } from "../../api/types";
import { SiteFooter } from "../../components/site/SiteFooter";
import { SiteNav } from "../../components/site/SiteNav";
import { CANOPY_EASE } from "../../components/site/motion";
import { Badge, Button, Modal } from "../../design-system";
import { CinematicHorizonEarth, EcoLensEmblem } from "./CinematicHorizonHero";
import { ProductAnatomyExplorer } from "./ProductAnatomyExplorer";
import { UseCaseCinemaReel } from "./UseCaseCinemaReel";

interface BlueprintItem {
  id: string;
  name: string;
  description?: string;
  data_status?: string;
  diagram: ProjectDiagram;
}

interface TemplateItem {
  id: string;
  name: string;
  description?: string;
  data_status?: string;
  diagram: ProjectDiagram;
}

interface MethodItem {
  id: string;
  name: string;
  unit: string;
}

interface UnitItem {
  symbol: string;
  name: string;
}

interface GlossaryEntry {
  term: string;
  meaning: string;
  mapping: string;
}

type StructureFilter = "all" | "boundary" | "circular" | "operations";

const QUICK_PROMPTS = [
  "1 t granular urea",
  "1 m² solar PV panel",
  "1 kg CEM I cement",
  "1 cotton shirt",
] as const;

const STRUCTURE_FILTERS: Array<[StructureFilter, string]> = [
  ["all", "All Structures"],
  ["boundary", "Cradle & Gate"],
  ["circular", "Circular"],
  ["operations", "Facility / Service"],
];

const STORAGE_KEY = "ecolens_active_project_v1";

function loadSavedProjectName(): string | null {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<ProjectDiagram>;
    return parsed?.project?.name || null;
  } catch {
    return null;
  }
}

function isValidDiagram(obj: unknown): obj is ProjectDiagram {
  if (!obj || typeof obj !== "object") return false;
  const d = obj as Partial<ProjectDiagram>;
  return Boolean(d.project && Array.isArray(d.nodes) && Array.isArray(d.edges));
}

function createBlankDiagram(
  defaultMethodId: string,
  defaultUnit: string,
  defaultScope: string,
): ProjectDiagram {
  return {
    project: {
      name: "Untitled LCA Project",
      scope: defaultScope,
      method: defaultMethodId,
      functional_unit: { node: "product_1", amount: 1, unit: defaultUnit },
    },
    nodes: [],
    edges: [],
    parameters: [],
  };
}

function dataStatusText(status?: string): string | null {
  const map: Record<string, string> = {
    published: "Published source (verbatim)",
    derived: "Derived from literature",
    synthetic: "Synthetic demo",
    structural: "Structural scaffold",
  };
  return map[String(status || "").toLowerCase()] || null;
}

function formatFuAmount(value?: number): string {
  if (typeof value !== "number" || !Number.isFinite(value)) return value == null ? "—" : String(value);
  return value.toLocaleString("en-US");
}

function structureGroup(bp: BlueprintItem): Exclude<StructureFilter, "all"> {
  const txt = `${bp.id} ${bp.name}`.toLowerCase();
  if (txt.includes("circular") || txt.includes("recycl")) return "circular";
  if (txt.includes("service") || txt.includes("gate_to_gate")) return "operations";
  return "boundary";
}

function BlueprintArtwork({ id, label = "" }: { id: string; label?: string }) {
  const lower = id.toLowerCase();
  let src = "/assets/hero-supply.jpg";
  let alt = label || "Supply chain manufacturing facility";
  if (lower.includes("grave")) {
    src = "/assets/ev-cutaway-3d.jpg";
    alt = label || "Full lifecycle vehicle assembly and recovery system";
  } else if (lower.includes("gate_to_gate")) {
    src = "/assets/reel-industrial.jpg";
    alt = label || "Cleanroom plant precision operations";
  } else if (lower.includes("circular") || lower.includes("recycl")) {
    src = "/assets/hero-circular.jpg";
    alt = label || "Closed-loop material sorting and circular recovery";
  } else if (lower.includes("service") || lower.includes("grid") || lower.includes("energy")) {
    src = "/assets/hero-renewable.jpg";
    alt = label || "Solar array and grid energy service infrastructure";
  } else if (lower === "blank") {
    src = "/assets/step-botanical-impact.jpg";
    alt = label || "Hands cradling a fresh botanical seedling for a blank canvas";
  }

  return (
    <img
      src={src}
      srcSet={`${src.replace(/\.jpg$/, "-640.jpg")} 640w, ${src} 1280w`}
      sizes="(max-width: 640px) 100vw, (max-width: 1024px) 50vw, 360px"
      width={640}
      height={360}
      alt={alt}
      loading="lazy"
      decoding="async"
      className="h-36 w-full object-cover transition-transform duration-300 group-hover:scale-[1.03]"
    />
  );
}

function TemplateArtwork({ id, label = "" }: { id: string; label?: string }) {
  const lower = id.toLowerCase();
  let src = "/assets/hero-supply.jpg";
  if (lower === "ammonia_urea") {
    src = "/assets/tmpl-ammonia-plant.jpg";
  } else if (lower === "bakery") {
    src = "/assets/tmpl-artisan-bakery.jpg";
  } else if (lower === "granular_urea_boundaries") {
    src = "/assets/canopy-lab.jpg";
  } else if (lower === "packaging") {
    src = "/assets/tmpl-corrugated-packaging.jpg";
  } else if (lower === "urea_cradle_to_grave") {
    src = "/assets/reel-agriculture.jpg";
  } else if (/solar|wind|power|grid|electric/.test(lower)) {
    src = "/assets/hero-renewable.jpg";
  } else if (/ev|battery|car|vehicle/.test(lower)) {
    src = "/assets/ev-cutaway-3d.jpg";
  } else if (/timber|wood|building|concrete/.test(lower)) {
    src = "/assets/reel-construction.jpg";
  } else if (/water|hydro/.test(lower)) {
    src = "/assets/canopy-hydrology.jpg";
  }

  return (
    <img
      src={src}
      srcSet={`${src.replace(/\.jpg$/, "-640.jpg")} 640w, ${src} 960w`}
      sizes="(max-width: 640px) 100vw, (max-width: 1024px) 50vw, 360px"
      width={640}
      height={360}
      alt={label || `${id} worked example photograph`}
      loading="lazy"
      decoding="async"
      className="h-36 w-full object-cover transition-transform duration-300 group-hover:scale-[1.03]"
    />
  );
}

export function LandingPage() {
  const reduceMotion = Boolean(useReducedMotion());
  const [structFilter, setStructFilter] = useState<StructureFilter>("all");
  const [previewBp, setPreviewBp] = useState<BlueprintItem | null>(null);

  const [blueprints, setBlueprints] = useState<BlueprintItem[]>([]);
  const [templates, setTemplates] = useState<TemplateItem[]>([]);
  const [methods, setMethods] = useState<MethodItem[]>([]);
  const [units, setUnits] = useState<UnitItem[]>([]);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [savedName, setSavedName] = useState<string | null>(null);
  const [installOs, setInstallOs] = useState<"mac" | "win">("mac");
  const [isDesktopApp, setIsDesktopApp] = useState(false);

  const [glossaryOpen, setGlossaryOpen] = useState(false);
  const [glossaryTerms, setGlossaryTerms] = useState<GlossaryEntry[] | null>(null);
  const [glossaryErr, setGlossaryErr] = useState<string | null>(null);
  const [toastMsg, setToastMsg] = useState<string | null>(null);
  const [agentQuery, setAgentQuery] = useState("");
  const [agentFlash, setAgentFlash] = useState(false);

  const agentInputRef = useRef<HTMLInputElement | null>(null);
  const agentNoDbRef = useRef<HTMLInputElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const flashTimerRef = useRef<number | null>(null);

  const applyQuickPrompt = useCallback((promptText: string) => {
    setAgentQuery(promptText);
    if (agentInputRef.current) {
      agentInputRef.current.value = promptText;
      agentInputRef.current.focus();
    }
    setAgentFlash(false);
    if (flashTimerRef.current) window.clearTimeout(flashTimerRef.current);
    window.requestAnimationFrame(() => setAgentFlash(true));
    flashTimerRef.current = window.setTimeout(() => setAgentFlash(false), 680);
  }, []);

  useEffect(() => {
    return () => {
      if (flashTimerRef.current) window.clearTimeout(flashTimerRef.current);
    };
  }, []);

  const showToast = useCallback((msg: string) => {
    setToastMsg(msg);
    window.setTimeout(() => setToastMsg((cur) => (cur === msg ? null : cur)), 3400);
  }, []);

  useEffect(() => {
    const root = document.documentElement;
    const onVis = () => root.setAttribute("data-motion-paused", document.hidden ? "true" : "false");
    onVis();
    document.addEventListener("visibilitychange", onVis);

    const animated = Array.from(
      document.querySelectorAll<HTMLElement>(
        ".animate-canopy-a, .animate-canopy-b, .animate-sunray, .animate-aaa-breathe, .landing-ribbon-bg svg",
      ),
    );
    const visibleByHost = new Map<Element, Set<Element>>();
    const touchedHosts = new Set<Element>();
    let io: IntersectionObserver | undefined;
    if (animated.length && typeof IntersectionObserver !== "undefined") {
      io = new IntersectionObserver(
        (entries) => {
          for (const entry of entries) {
            const host = entry.target.closest("section") || entry.target.parentElement;
            if (!host) continue;
            touchedHosts.add(host);
            let visible = visibleByHost.get(host);
            if (!visible) {
              visible = new Set<Element>();
              visibleByHost.set(host, visible);
            }
            if (entry.isIntersecting) visible.add(entry.target);
            else visible.delete(entry.target);
            host.setAttribute("data-motion-paused", visible.size > 0 ? "false" : "true");
          }
        },
        { threshold: 0.01 },
      );
      animated.forEach((el) => io?.observe(el));
    }

    return () => {
      document.removeEventListener("visibilitychange", onVis);
      io?.disconnect();
      root.removeAttribute("data-motion-paused");
      touchedHosts.forEach((host) => host.removeAttribute("data-motion-paused"));
    };
  }, []);

  useEffect(() => {
    setSavedName(loadSavedProjectName());
    const desktopFlag = Boolean(
      (window as unknown as { ecolensDesktop?: { isDesktop?: boolean } }).ecolensDesktop?.isDesktop,
    );
    setIsDesktopApp(desktopFlag);
    const ua = `${navigator.userAgent || ""} ${navigator.platform || ""}`;
    setInstallOs(/Windows|Win32|Win64|WOW64/i.test(ua) ? "win" : "mac");

    void fetchAppConfig().then(setConfig).catch(() => {});

    let cancelled = false;
    (async () => {
      try {
        const [bpRes, tmplRes, methRes, unitRes] = await Promise.all([
          requestJson<BlueprintItem[]>("/api/blueprints"),
          requestJson<TemplateItem[]>("/api/templates"),
          requestJson<MethodItem[]>("/api/library/methods"),
          requestJson<UnitItem[]>("/api/library/units"),
        ]);
        if (cancelled) return;
        setBlueprints(bpRes || []);
        setTemplates(tmplRes || []);
        setMethods(methRes || []);
        setUnits(unitRes || []);
      } catch (err) {
        if (cancelled) return;
        setLoadError(err instanceof Error ? err.message : "Failed to reach EcoLens API");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const primaryBlueprintId =
    blueprints.find((b) => b.id === "cradle_to_gate")?.id || blueprints[0]?.id || "cradle_to_gate";

  const launchPrimaryBlueprint = () => {
    window.location.href = `/app.html?blueprint=${encodeURIComponent(primaryBlueprintId)}`;
  };

  const openBlankCanvas = () => {
    const diag = createBlankDiagram(
      config?.default_method || methods[0]?.id || "gwp100_ar6",
      config?.default_unit || units[0]?.symbol || "kg",
      config?.default_scope || "",
    );
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(diag));
      window.localStorage.removeItem("ecolens_baseline_project_v1");
    } catch {
      // Ignore storage quota issues
    }
    window.location.href = "/app.html?blank=1";
  };

  const handleAgentQuickLaunch = (e: FormEvent) => {
    e.preventDefault();
    const promptVal = (agentInputRef.current?.value || agentQuery || "").trim();
    const noDb = Boolean(agentNoDbRef.current?.checked);
    const modeParam = noDb ? "&data_mode=no_database" : "";
    const promptParam = promptVal ? `&prompt=${encodeURIComponent(promptVal)}` : "";
    window.location.href = `/app.html?agent=1${promptParam}${modeParam}`;
  };

  const handleOpenGlossary = async () => {
    setGlossaryOpen(true);
    if (glossaryTerms !== null) return;
    setGlossaryErr(null);
    try {
      const terms = await requestJson<GlossaryEntry[]>("/api/docs/glossary");
      setGlossaryTerms(terms);
    } catch (err) {
      setGlossaryErr(err instanceof Error ? err.message : "Failed to load glossary");
    }
  };

  const visibleBlueprints = useMemo(() => {
    if (structFilter === "all") return blueprints;
    return blueprints.filter((bp) => structureGroup(bp) === structFilter);
  }, [blueprints, structFilter]);

  const dmgUrl = config?.desktop_dmg_url || "";
  const winUrl = config?.desktop_win_url || "";
  const dmgFile = config?.desktop_dmg_filename || "EcoLens-2.2.0-arm64.dmg";
  const winFile = config?.desktop_win_filename || "EcoLens-2.2.0-win-x64.exe";

  return (
    <div className="min-h-[100svh] bg-[var(--bg-app)] text-[var(--text-primary)] font-[var(--font-sans)] overflow-x-clip">
      <input
        ref={fileInputRef}
        id="landing-file-input"
        type="file"
        accept=".json,application/json"
        className="hidden"
        onChange={async (e) => {
          const file = e.target.files?.[0];
          if (!file) return;
          try {
            const parsed = JSON.parse(await file.text());
            if (!isValidDiagram(parsed)) {
              showToast("Invalid EcoLens diagram JSON structure.");
              return;
            }
            window.localStorage.setItem(STORAGE_KEY, JSON.stringify(parsed));
            window.location.href = "/app.html";
          } catch {
            showToast("Invalid JSON file.");
          } finally {
            e.target.value = "";
          }
        }}
      />

      <SiteNav
        active="home"
        transparentHero
        onImportJson={() => fileInputRef.current?.click()}
        onOpenGlossary={() => void handleOpenGlossary()}
      />

      {/* SECTION 1 — Dual-Theme AAA Game-Menu Horizon Hero (Light: Golden Sunrise / Dark: Starry Midnight Earth) */}
      <section
        id="hero"
        tabIndex={-1}
        aria-label="EcoLens overview"
        style={{ colorScheme: "dark" }}
        className="relative overflow-hidden bg-[#040E08] dark:bg-[#030710] transition-colors duration-1000 text-[#F3F5EF] px-4 sm:px-6 min-h-[640px] h-[min(calc(100svh-3.5rem),58vw)] max-h-[880px] flex flex-col items-center justify-start pt-10 sm:pt-14"
      >
        <CinematicHorizonEarth />

        {/* Centered Emblem, Split Brand, Value Proposition, and Two Clean CTAs */}
        <motion.div
          id="main-content"
          tabIndex={-1}
          initial={reduceMotion ? false : { opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.55, ease: CANOPY_EASE }}
          className="relative z-10 mx-auto max-w-3xl w-full text-center space-y-3.5 sm:space-y-4"
        >
          <span className="relative mx-auto inline-flex items-center justify-center">
            <span
              aria-hidden="true"
              className="pointer-events-none absolute -inset-5 rounded-full opacity-90"
              style={{
                background:
                  "radial-gradient(circle, rgba(204,246,107,0.42) 0%, rgba(145,235,116,0.22) 32%, rgba(74,222,128,0.08) 60%, transparent 82%)",
              }}
            />
            <EcoLensEmblem className="relative h-14 w-14 sm:h-16 sm:w-16 drop-shadow-[0_0_24px_rgba(204,246,107,0.78)]" variant="hero" />
          </span>

          <h1 className="font-[var(--font-display)] text-5xl sm:text-[4.25rem] font-extrabold tracking-tight leading-none drop-shadow-[0_4px_24px_rgba(8,11,9,0.45)]">
            <span className="text-white">ECO </span>
            <span className="text-[#A4EC68]">Lens</span>
          </h1>

          <div className="mx-auto max-w-2xl space-y-2.5">
            <p className="font-[var(--font-display)] text-xl sm:text-[2rem] font-bold tracking-tight text-white leading-tight">
              The transparent LCA platform for a
              <br className="hidden sm:inline" />{" "}
              <span className="text-[#CCF66B]">sustainable Earth.</span>
            </p>
            <div
              aria-hidden="true"
              className="mx-auto h-[1.5px] w-48 sm:w-64 bg-gradient-to-r from-transparent via-[#D9FC79] to-transparent opacity-95 shadow-[0_0_16px_rgba(204,246,107,0.92)]"
            />
          </div>

          <p className="mx-auto max-w-lg text-sm sm:text-[15px] leading-relaxed text-[#DCE5D9]">
            Model products, processes, and supply chains visually. Connect verified LCI databases and inspect deterministic Leontief matrix math.
          </p>

          <div className="flex flex-wrap items-center justify-center gap-3.5 pt-1.5">
            <Button
              id="btn-start-lca"
              variant="lime"
              size="lg"
              onClick={launchPrimaryBlueprint}
              className="!bg-gradient-to-b !from-[#E5FD8A] !via-[#CEF763] !to-[#A3DF39] !text-[#0A180D] !font-semibold shadow-[0_0_36px_rgba(204,246,107,0.62)]"
            >
              <EcoLensEmblem className="h-4 w-4 shrink-0" variant="dark" />
              <span>Start Exploring</span>
              <ArrowRight className="h-4 w-4" />
            </Button>
            <a
              href="#use-case-reel"
              onClick={(e) => {
                e.preventDefault();
                document.getElementById("use-case-reel")?.scrollIntoView({ behavior: "smooth" });
              }}
            >
              <Button
                variant="secondary"
                size="lg"
                className="!bg-[#121D14]/88 !border-white/25 !text-[#F3F5EF] hover:!bg-white/15"
              >
                <Layers className="h-3.5 w-3.5 text-[#CCF66B]" />
                <span>Use Cases</span>
              </Button>
            </a>
          </div>
        </motion.div>
      </section>

      {/* WORKSPACE & AI AGENT COMMAND DOCK (Supports Light & Dark Theme without affecting the Hero) */}
      <section
        id="workspace-dock"
        className="border-y border-[var(--border)] bg-[var(--bg-app)] px-4 sm:px-6 py-4 text-[var(--text-primary)]"
      >
        <div className="mx-auto max-w-7xl space-y-2.5">
          <div className="flex flex-col lg:flex-row items-stretch lg:items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-2 rounded-full border border-[var(--border)] bg-[var(--bg-elevated)] px-3 py-1 text-xs text-[var(--text-secondary)]">
                <span className="h-2 w-2 rounded-full bg-[var(--brand)] dark:bg-[#B7E47B]" />
                <span id="landing-project-pill">
                  {savedName ? `Saved Project: ${savedName}` : "Universal Visual LCA Workspace"}
                </span>
              </span>
              <Button id="btn-try-demo" variant="secondary" size="sm" onClick={launchPrimaryBlueprint}>
                Start Cradle-to-Gate
              </Button>
              <Button id="btn-new-blank" variant="secondary" size="sm" onClick={openBlankCanvas}>
                Blank Canvas
              </Button>
              <Button
                id="btn-resume-saved"
                variant="secondary"
                size="sm"
                disabled={!savedName}
                onClick={() => {
                  window.location.href = "/app.html";
                }}
              >
                Resume Saved Work
              </Button>
            </div>

            <form
              id="landing-agent-form"
              action="/app.html"
              method="get"
              onSubmit={handleAgentQuickLaunch}
              className={`flex flex-col sm:flex-row sm:items-center gap-2 lg:flex-1 lg:max-w-[560px] rounded-xl border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 py-2 sm:py-1.5 shadow-[var(--shadow-sm)] focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-[var(--accent)] ${
                agentFlash ? "agent-input-flash border-[var(--brand)]" : ""
              }`}
              aria-label="Ask LCA Agent quick launcher"
            >
              <input type="hidden" name="agent" value="1" />
              <div className="flex flex-1 min-w-0 items-center gap-1.5">
                <Bot className="ml-1 h-4 w-4 shrink-0 text-[var(--brand)] dark:text-[#B7E47B]" />
                <input
                  ref={agentInputRef}
                  id="landing-agent-input"
                  name="prompt"
                  type="text"
                  value={agentQuery}
                  onChange={(e) => setAgentQuery(e.target.value)}
                  placeholder="Draft an LCA (e.g. EV battery)..."
                  aria-describedby="landing-agent-hint"
                  className="min-w-0 w-full sm:min-w-[235px] flex-1 bg-transparent px-1.5 py-1 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:outline-none focus-visible:outline-none"
                />
                {agentQuery && (
                  <button
                    type="button"
                    onClick={() => {
                      setAgentQuery("");
                      agentInputRef.current?.focus();
                    }}
                    aria-label="Clear prompt"
                    className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-md text-[var(--text-muted)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)] cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                )}
              </div>
              <div className="flex items-center justify-between sm:justify-end gap-2 shrink-0">
                <label
                  className="inline-flex cursor-pointer items-center gap-1.5 whitespace-nowrap rounded-lg border border-[var(--border)] bg-[var(--bg-elevated)] px-2.5 py-1.5 sm:px-2 sm:py-1 text-xs text-[var(--text-secondary)]"
                  title="Build strictly from your inputs without database lookups"
                >
                  <input ref={agentNoDbRef} id="landing-agent-nodb" name="data_mode" value="no_database" type="checkbox" />
                  <span>No DB</span>
                </label>
                <Button id="btn-landing-agent" variant="primary" size="sm" type="submit">
                  Ask LCA Agent →
                </Button>
              </div>
            </form>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Starter prompt suggestions">
              <span className="inline-flex items-center gap-1 text-[var(--text-muted)] mr-0.5">
                <Sparkles className="h-3 w-3 text-[var(--brand)] dark:text-[#B7E47B]" />
                Try:
              </span>
              {QUICK_PROMPTS.map((chip) => {
                const isSelected = agentQuery === chip;
                return (
                  <button
                    key={chip}
                    type="button"
                    onClick={() => applyQuickPrompt(chip)}
                    className={`whitespace-nowrap rounded-full border px-2.5 py-0.5 text-xs transition-[background-color,border-color,color,transform] duration-[var(--motion-fast)] active:translate-y-px cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)] ${
                      isSelected
                        ? "border-[var(--brand)] bg-[var(--brand-soft)] text-[var(--text-primary)] font-semibold"
                        : "border-[var(--border)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:border-[var(--border-strong)] hover:text-[var(--text-primary)]"
                    }`}
                  >
                    {chip}
                  </button>
                );
              })}
            </div>
            <span id="landing-agent-hint" className="hidden sm:inline-flex items-center gap-1 text-[var(--text-muted)]">
              <kbd className="inline-flex items-center gap-0.5 rounded border border-[var(--border)] bg-[var(--bg-surface)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--text-secondary)]">
                Enter <CornerDownLeft className="h-2.5 w-2.5" />
              </kbd>
              <span>to launch</span>
            </span>
          </div>
        </div>
      </section>

      {/* SECTION 2 — Clean Widescreen Industry Reel */}
      <UseCaseCinemaReel />

      {/* SECTION 3 — Interactive 3D Cutaway & Multi-Domain Explorer */}
      <ProductAnatomyExplorer />

      {/* SECTION 4 — Filterable Starting Structures Template Gallery */}
      <section id="starting-structures" style={{ contain: "layout style" }} className="bg-[var(--bg-app)] py-20 px-4 sm:px-6 text-[var(--text-primary)]">
        <div className="mx-auto max-w-7xl space-y-7">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div className="space-y-2">
              <Badge tone="lime">Starting Structures Gallery</Badge>
              <h2 className="font-[var(--font-display)] text-3xl font-extrabold sm:text-4xl">
                Choose a Starting Structure
              </h2>
              <p className="max-w-2xl text-sm text-[var(--text-secondary)]">
                Ready-to-edit lifecycle scaffolds for products, industrial facilities, closed-loop recycling, and services.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <div
                className="flex flex-wrap items-center gap-2"
                role="tablist"
                aria-label="Filter starting structures"
                onKeyDown={(e) => {
                  if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
                  e.preventDefault();
                  const curIdx = Math.max(
                    0,
                    STRUCTURE_FILTERS.findIndex(([id]) => id === structFilter),
                  );
                  const delta = e.key === "ArrowRight" ? 1 : -1;
                  const nextIdx = (curIdx + delta + STRUCTURE_FILTERS.length) % STRUCTURE_FILTERS.length;
                  setStructFilter(STRUCTURE_FILTERS[nextIdx][0]);
                  const tabs = e.currentTarget.querySelectorAll<HTMLButtonElement>('[role="tab"]');
                  tabs[nextIdx]?.focus();
                }}
              >
                {STRUCTURE_FILTERS.map(([fid, label]) => (
                  <button
                    key={fid}
                    type="button"
                    role="tab"
                    aria-selected={structFilter === fid}
                    tabIndex={structFilter === fid ? 0 : -1}
                    onClick={() => setStructFilter(fid)}
                    className={`whitespace-nowrap rounded-full border px-3 py-1 text-xs font-semibold transition-[background-color,border-color,color,transform] duration-[var(--motion-fast)] active:translate-y-px cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)] ${
                      structFilter === fid
                        ? "border-[var(--brand)] bg-[var(--brand)] text-[#F3F5EF] shadow-[0_4px_12px_rgba(30,117,80,0.24)]"
                        : "border-[var(--border)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:border-[var(--border-strong)] hover:text-[var(--text-primary)]"
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>
              {structFilter !== "all" && (
                <button
                  type="button"
                  onClick={() => setStructFilter("all")}
                  className="inline-flex whitespace-nowrap items-center gap-1 rounded-full border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 py-1 text-xs font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)] cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]"
                >
                  <X className="h-3 w-3" />
                  <span>Clear filter</span>
                </button>
              )}
              <span id="blueprint-status" className="rounded-full border border-[var(--border)] bg-[var(--bg-elevated)] px-3 py-1 font-mono text-xs text-[var(--text-secondary)]">
                {loadError
                  ? "API error"
                  : `Showing ${visibleBlueprints.length + (structFilter === "all" ? 1 : 0)} of ${blueprints.length + 1} structures`}
              </span>
            </div>
          </div>

          <div id="blueprint-grid" className="starter-grid grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {visibleBlueprints.length === 0 && structFilter !== "all" && (
              <div className="sm:col-span-2 lg:col-span-3 rounded-2xl border border-[var(--border)] bg-[var(--bg-surface)] p-8 text-center space-y-3">
                <p className="text-sm font-semibold text-[var(--text-primary)]">
                  No starting structures match this filter.
                </p>
                <p className="text-xs text-[var(--text-secondary)]">
                  Clear the active filter to browse all available lifecycle scaffolds and the blank canvas.
                </p>
                <Button variant="secondary" size="sm" onClick={() => setStructFilter("all")}>
                  Clear filter
                </Button>
              </div>
            )}
            {visibleBlueprints.map((bp) => {
              const status = dataStatusText(bp.data_status);
              return (
                <article
                  key={bp.id}
                  className="group card flex flex-col justify-between rounded-2xl border border-[var(--border)] bg-[var(--bg-surface)] p-5 shadow-[var(--shadow-sm)] transition-[transform,border-color,box-shadow] duration-[var(--motion-fast)] ease-[var(--ease-canopy)] hover:-translate-y-0.5 hover:border-[var(--border-strong)] hover:shadow-[0_12px_28px_rgba(30,117,80,0.14)]"
                >
                  <div>
                    <div className="overflow-hidden rounded-xl border border-[var(--border)] bg-[#080B09]">
                      <BlueprintArtwork id={bp.id} label={bp.name} />
                    </div>
                    <div className="mt-3 flex flex-wrap gap-1.5">
                      <Badge tone="lime">
                        {bp.diagram?.nodes?.length || 0} steps · {bp.diagram?.edges?.length || 0} flows
                      </Badge>
                      {status && <Badge tone="neutral">{status}</Badge>}
                    </div>
                    <h3 className="mt-3 font-[var(--font-display)] text-lg font-bold">
                      {bp.name.replace(/\s+Structure$/i, "")}
                    </h3>
                    <p className="mt-1.5 text-xs leading-relaxed text-[var(--text-secondary)]">
                      {bp.description}
                    </p>
                  </div>
                  <div className="mt-5 flex items-center justify-between gap-2 border-t border-[var(--border)] pt-3">
                    <button
                      type="button"
                      onClick={() => setPreviewBp(bp)}
                      className="inline-flex items-center gap-1 rounded-lg border border-[var(--border)] bg-[var(--bg-elevated)] px-2.5 py-1.5 text-xs font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)] cursor-pointer"
                    >
                      <Eye className="h-3.5 w-3.5" />
                      <span>Preview</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        window.location.href = `/app.html?blueprint=${encodeURIComponent(bp.id)}`;
                      }}
                      className="inline-flex whitespace-nowrap items-center gap-1 rounded-lg bg-[#1E7550] px-3 py-1.5 text-xs font-semibold text-[#F3F5EF] hover:bg-[#248a5f] active:translate-y-px transition-[background-color,transform] duration-[var(--motion-fast)] cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]"
                    >
                      Use structure →
                    </button>
                  </div>
                </article>
              );
            })}

            {structFilter === "all" && (
              <article className="group card flex flex-col justify-between rounded-2xl border border-[var(--border)] bg-[var(--bg-surface)] p-5 shadow-sm transition hover:-translate-y-0.5 hover:border-[var(--border-strong)]">
                <div>
                  <div className="overflow-hidden rounded-xl border border-[var(--border)] bg-[#080B09]">
                    <BlueprintArtwork id="blank" label="Blank Canvas" />
                  </div>
                  <div className="mt-3 flex flex-wrap gap-1.5">
                    <Badge tone="neutral">Minimal · 3 nodes</Badge>
                  </div>
                  <h3 className="mt-3 font-[var(--font-display)] text-lg font-bold">Blank Canvas</h3>
                  <p className="mt-1.5 text-xs leading-relaxed text-[var(--text-secondary)]">
                    Start from a clean Process → Product graph and drag custom blocks from the Library.
                  </p>
                </div>
                <div className="mt-5 flex items-center justify-between gap-2 border-t border-[var(--border)] pt-3">
                  <span className="font-mono text-xs text-[var(--text-muted)]">Custom model</span>
                  <button
                    id="card-new-blank"
                    type="button"
                    onClick={openBlankCanvas}
                    className="inline-flex items-center gap-1 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-elevated)] px-3 py-1.5 text-xs font-semibold text-[var(--text-primary)] cursor-pointer"
                  >
                    Open Blank →
                  </button>
                </div>
              </article>
            )}
          </div>
        </div>
      </section>

      {/* SECTION 8 — Curated Worked Examples */}
      <section id="starter-templates" style={{ contain: "layout style" }} className="border-y border-[var(--border)] bg-[var(--bg-surface)] py-20 px-4 sm:px-6 text-[var(--text-primary)]">
        <div className="mx-auto max-w-7xl space-y-8">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div className="space-y-2">
              <Badge tone="emerald">Reference Models</Badge>
              <h2 className="font-[var(--font-display)] text-3xl font-extrabold sm:text-4xl">
                Worked Example Studies
              </h2>
              <p className="max-w-2xl text-sm text-[var(--text-secondary)]">
                Inspect genuine complete product systems—complete with boundaries, functional units, and underlying exchanges.
              </p>
            </div>
            <span id="template-status" className="rounded-full border border-[var(--border)] bg-[var(--bg-elevated)] px-3 py-1 font-mono text-xs text-[var(--text-secondary)]">
              {loadError ? "API error" : `${templates.length} worked example${templates.length === 1 ? "" : "s"}`}
            </span>
          </div>

          {loadError ? (
            <div role="alert" className="flex items-start gap-2.5 rounded-2xl border border-[var(--err)]/40 bg-[var(--err-soft)] p-6 text-[var(--text-primary)]">
              <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-[var(--err)]" />
              <div>
                <strong>Error: Could not load worked examples from API.</strong>
                <p className="mt-1 text-xs text-[var(--text-secondary)]">{loadError}</p>
              </div>
            </div>
          ) : (
            <div id="template-grid" className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
              {templates.map((tmpl) => {
                const status = dataStatusText(tmpl.data_status);
                return (
                  <article
                    key={tmpl.id}
                    className="group flex flex-col justify-between rounded-2xl border border-[var(--border)] bg-[var(--bg-app)] p-5 shadow-[var(--shadow-sm)] transition-[transform,border-color,box-shadow] duration-[var(--motion-fast)] ease-[var(--ease-canopy)] hover:-translate-y-0.5 hover:border-[var(--border-strong)] hover:shadow-[0_12px_28px_rgba(30,117,80,0.14)]"
                  >
                    <div>
                      <div className="overflow-hidden rounded-xl border border-[var(--border)] bg-[#080B09]">
                        <TemplateArtwork id={tmpl.id} label={tmpl.name} />
                      </div>
                      <div className="mt-3 flex flex-wrap gap-1.5">
                        <Badge tone="lime">
                          {tmpl.diagram?.nodes?.length || 0} steps · {tmpl.diagram?.edges?.length || 0} flows
                        </Badge>
                        {status && <Badge tone="neutral">{status}</Badge>}
                      </div>
                      <h3 className="mt-3 font-[var(--font-display)] text-lg font-bold">{tmpl.name}</h3>
                      <p className="mt-1.5 text-xs leading-relaxed text-[var(--text-secondary)]">
                        {tmpl.description || "Explore this worked example footprint."}
                      </p>
                    </div>
                    <div className="mt-5 flex items-center justify-between gap-2 border-t border-[var(--border)] pt-3">
                      <span className="font-mono text-xs text-[var(--text-muted)]">
                        FU: {formatFuAmount(tmpl.diagram?.project?.functional_unit?.amount)} {tmpl.diagram?.project?.functional_unit?.unit}
                      </span>
                      <button
                        type="button"
                        onClick={() => {
                          window.location.href = `/app.html?template=${encodeURIComponent(tmpl.id)}`;
                        }}
                        className="whitespace-nowrap rounded-lg bg-[#1E7550] px-3 py-1.5 text-xs font-semibold text-[#F3F5EF] hover:bg-[#248a5f] active:translate-y-px transition-[background-color,transform] duration-[var(--motion-fast)] cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]"
                      >
                        Explore example →
                      </button>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </div>
      </section>

      {/* SECTION 5 — Desktop Application Section */}
      {!isDesktopApp && (
        <section id="desktop-app" data-desktop-hide className="border-t border-[var(--border)] bg-[var(--bg-surface)] py-20 px-4 sm:px-6 text-[var(--text-primary)]">
          <div className="mx-auto grid max-w-7xl gap-10 lg:grid-cols-12 lg:items-start">
            <div className="lg:col-span-6 space-y-4">
              <Badge tone="emerald">Desktop Application</Badge>
              <h2 className="font-[var(--font-display)] text-3xl font-extrabold sm:text-4xl">
                Install EcoLens on macOS &amp; Windows
              </h2>
              <p className="text-sm leading-relaxed text-[var(--text-secondary)]">
                Run EcoLens locally inside Electron with an embedded Python matrix solver and dedicated local storage for full EcoSpold v1 &amp; openLCA databases.
              </p>

              <div className="flex flex-wrap gap-3 pt-1">
                <a
                  id="btn-download-dmg"
                  href={dmgUrl || "#desktop-app"}
                  download={dmgUrl ? dmgFile : undefined}
                  aria-disabled={dmgUrl ? undefined : "true"}
                  target={/^https?:\/\//i.test(dmgUrl) ? "_blank" : undefined}
                  rel={/^https?:\/\//i.test(dmgUrl) ? "noopener noreferrer" : undefined}
                  className={`inline-flex items-center gap-2 rounded-full px-5 py-2.5 text-sm font-semibold transition ${
                    dmgUrl
                      ? "bg-[#1E7550] text-[#F3F5EF] hover:bg-[#165b3d]"
                      : "border border-[var(--border)] bg-[var(--bg-elevated)] text-[var(--text-muted)] opacity-75 pointer-events-none"
                  }`}
                >
                  <Download className="h-4 w-4" />
                  <span>{dmgUrl ? "Download for macOS (.dmg)" : "macOS (.dmg) Unavailable"}</span>
                </a>

                <a
                  id="btn-download-win"
                  href={winUrl || "#desktop-app"}
                  download={winUrl ? winFile : undefined}
                  aria-disabled={winUrl ? undefined : "true"}
                  target={/^https?:\/\//i.test(winUrl) ? "_blank" : undefined}
                  rel={/^https?:\/\//i.test(winUrl) ? "noopener noreferrer" : undefined}
                  className={`inline-flex items-center gap-2 rounded-full border px-5 py-2.5 text-sm font-semibold transition ${
                    winUrl
                      ? "border-[var(--border-strong)] bg-[var(--bg-elevated)] text-[var(--text-primary)] hover:border-[var(--brand)]"
                      : "border-[var(--border)] bg-[var(--bg-app)] text-[var(--text-muted)] opacity-75 pointer-events-none"
                  }`}
                >
                  <Download className="h-4 w-4" />
                  <span>{winUrl ? "Download for Windows (.exe)" : "Windows (.exe) Unavailable"}</span>
                </a>
              </div>

              <div className="grid gap-1 text-xs font-mono text-[var(--text-secondary)]">
                <span id="dmg-meta-label">
                  macOS Apple Silicon (arm64) · {dmgFile}{dmgUrl ? "" : " (not uploaded on this host)"}
                </span>
                <span id="win-meta-label">
                  Windows x64 (NSIS) · {winFile}{winUrl ? "" : " (not uploaded on this host)"}
                </span>
              </div>

              <div className="flex items-start gap-2 rounded-xl border border-amber-500/35 bg-amber-500/10 p-3 text-xs text-[var(--text-secondary)]">
                <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-500" />
                <span>
                  Community desktop installers are unsigned; inspect SHA-256 checksums (<code className="font-mono text-[11px]">SHA256SUMS-mac.txt</code> / <code className="font-mono text-[11px]">SHA256SUMS-win.txt</code>) on the GitHub release before installing.
                </span>
              </div>
            </div>

            <div className="lg:col-span-6 rounded-2xl border border-[var(--border)] bg-[var(--bg-app)] p-6 shadow-sm">
              <div className="flex items-center justify-between gap-3 border-b border-[var(--border)] pb-3">
                <h3 className="font-[var(--font-display)] text-base font-bold">Installation Steps</h3>
                <div
                  className="inline-flex rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-0.5"
                  role="tablist"
                  aria-label="Choose desktop operating system"
                  onKeyDown={(e) => {
                    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
                    e.preventDefault();
                    const next = installOs === "mac" ? "win" : "mac";
                    setInstallOs(next);
                    const nextBtn = document.getElementById(next === "mac" ? "tab-install-mac" : "tab-install-win");
                    nextBtn?.focus();
                  }}
                >
                  <button
                    id="tab-install-mac"
                    type="button"
                    role="tab"
                    aria-selected={installOs === "mac"}
                    aria-controls="install-steps-mac"
                    tabIndex={installOs === "mac" ? 0 : -1}
                    onClick={() => setInstallOs("mac")}
                    className={`whitespace-nowrap rounded-lg px-3 py-1 text-xs font-semibold cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)] ${
                      installOs === "mac" ? "bg-[#1E7550] text-[#F3F5EF]" : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                    }`}
                  >
                    macOS (.dmg)
                  </button>
                  <button
                    id="tab-install-win"
                    type="button"
                    role="tab"
                    aria-selected={installOs === "win"}
                    aria-controls="install-steps-win"
                    tabIndex={installOs === "win" ? 0 : -1}
                    onClick={() => setInstallOs("win")}
                    className={`whitespace-nowrap rounded-lg px-3 py-1 text-xs font-semibold cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)] ${
                      installOs === "win" ? "bg-[#1E7550] text-[#F3F5EF]" : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                    }`}
                  >
                    Windows (.exe)
                  </button>
                </div>
              </div>

              <ol
                id="install-steps-mac"
                role="tabpanel"
                aria-labelledby="tab-install-mac"
                className={`mt-4 list-decimal pl-5 space-y-2.5 text-sm text-[var(--text-secondary)]${installOs === "mac" ? "" : " hidden"}`}
              >
                <li>
                  Double-click <code id="dmg-file-inline" className="font-mono text-xs">{dmgFile}</code> and drag{" "}
                  <strong className="text-[var(--text-primary)]">EcoLens.app</strong> into your <strong className="text-[var(--text-primary)]">Applications</strong> folder.
                </li>
                <li>
                  If macOS Gatekeeper warns on an unsigned build, run{" "}
                  <code className="font-mono text-xs">xattr -cr /Applications/EcoLens.app</code> once in Terminal.
                </li>
                <li>Launch <strong className="text-[var(--text-primary)]">EcoLens</strong>—no Python setup required.</li>
              </ol>

              <ol
                id="install-steps-win"
                role="tabpanel"
                aria-labelledby="tab-install-win"
                className={`mt-4 list-decimal pl-5 space-y-2.5 text-sm text-[var(--text-secondary)]${installOs === "win" ? "" : " hidden"}`}
              >
                <li>
                  Double-click <code id="win-file-inline" className="font-mono text-xs">{winFile}</code> to install{" "}
                  <strong className="text-[var(--text-primary)]">EcoLens</strong> with Start Menu &amp; Desktop shortcuts.
                </li>
                <li>
                  Verify optional installer checksum against <code className="font-mono text-xs">SHA256SUMS-win.txt</code> attached to the GitHub release.
                </li>
                <li>Launch <strong className="text-[var(--text-primary)]">EcoLens</strong>—database packs and solver run locally.</li>
              </ol>
            </div>
          </div>
        </section>
      )}

      {/* SECTION 5 — Closing CTA & Unified Footer */}
      <section
        id="cta"
        className="relative overflow-hidden border-t border-[var(--border)] bg-[var(--bg-subtle)] py-20 px-4 sm:px-6 text-center text-[var(--text-primary)]"
      >
        <div
          className="pointer-events-none absolute inset-0"
          style={{
            background: "radial-gradient(ellipse 65% 60% at 50% 50%, var(--brand-soft), transparent 72%)",
          }}
        />
        <div className="relative mx-auto max-w-3xl space-y-5">
          <Badge tone="lime">Start Modelling</Badge>
          <h2 className="font-[var(--font-display)] text-3xl font-extrabold sm:text-5xl">
            Make the invisible connections visible.
          </h2>
          <p className="text-sm leading-relaxed text-[var(--text-secondary)] sm:text-base">
            Open an interactive lifecycle canvas, trace every unit and characterization factor, and export audit-ready reports.
          </p>
          <div className="flex flex-wrap items-center justify-center gap-3 pt-2">
            <Button id="btn-cta-start" variant="lime" size="lg" onClick={launchPrimaryBlueprint}>
              Launch EcoLens →
            </Button>
            {!isDesktopApp && dmgUrl && (
              <a id="btn-cta-dmg" href={dmgUrl} download={dmgFile}>
                <Button variant="secondary" size="lg">Download macOS (.dmg)</Button>
              </a>
            )}
            {!isDesktopApp && winUrl && (
              <a id="btn-cta-win" href={winUrl} download={winFile}>
                <Button variant="secondary" size="lg">Download Windows (.exe)</Button>
              </a>
            )}
          </div>
        </div>
      </section>

      <SiteFooter onOpenGlossary={() => void handleOpenGlossary()} />

      {/* Starting Structure Quick Preview Modal */}
      <Modal
        open={Boolean(previewBp)}
        onClose={() => setPreviewBp(null)}
        title={previewBp?.name || "Structure Preview"}
        badge="Starting Structure Preview"
        maxWidthClass="max-w-2xl"
      >
        {previewBp && (
          <div className="space-y-4">
            <div className="overflow-hidden rounded-xl border border-[var(--border)] bg-[#080B09]">
              <BlueprintArtwork id={previewBp.id} label={previewBp.name} />
            </div>
            <p className="text-sm leading-relaxed text-[var(--text-secondary)]">
              {previewBp.description}
            </p>
            <div className="grid grid-cols-3 gap-2 text-xs">
              <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-elevated)] p-2.5">
                <div className="text-[var(--text-muted)]">Steps</div>
                <div className="font-mono font-bold">{previewBp.diagram?.nodes?.length || 0}</div>
              </div>
              <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-elevated)] p-2.5">
                <div className="text-[var(--text-muted)]">Flows</div>
                <div className="font-mono font-bold">{previewBp.diagram?.edges?.length || 0}</div>
              </div>
              <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-elevated)] p-2.5">
                <div className="text-[var(--text-muted)]">Functional Unit</div>
                <div className="font-mono font-bold">
                  {formatFuAmount(previewBp.diagram?.project?.functional_unit?.amount)}{" "}
                  {previewBp.diagram?.project?.functional_unit?.unit}
                </div>
              </div>
            </div>
            <div className="flex justify-end gap-2 border-t border-[var(--border)] pt-3">
              <Button variant="secondary" size="sm" onClick={() => setPreviewBp(null)}>
                Close
              </Button>
              <Button
                variant="lime"
                size="sm"
                onClick={() => {
                  window.location.href = `/app.html?blueprint=${encodeURIComponent(previewBp.id)}`;
                }}
              >
                Use this structure →
              </Button>
            </div>
          </div>
        )}
      </Modal>

      {/* Live Glossary Modal (/api/docs/glossary) */}
      <Modal
        open={glossaryOpen}
        onClose={() => setGlossaryOpen(false)}
        title="LCA Glossary & Concepts"
        badge="Reference Documentation"
        maxWidthClass="max-w-3xl"
      >
        {glossaryErr ? (
          <p role="alert" className="rounded-lg border border-[var(--err)]/40 bg-[var(--err-soft)] px-3 py-2 text-sm text-[var(--flow-emission)]">
            <strong>Error:</strong> {glossaryErr}
          </p>
        ) : glossaryTerms === null ? (
          <p className="text-sm text-[var(--text-secondary)]">Loading glossary...</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-[var(--border)] text-[var(--text-muted)]">
                  <th className="px-3 py-2">Term</th>
                  <th className="px-3 py-2">Meaning</th>
                  <th className="px-3 py-2">EcoLens Mapping</th>
                </tr>
              </thead>
              <tbody>
                {glossaryTerms.map((t) => (
                  <tr key={t.term} className="border-b border-[var(--border)]">
                    <td className="px-3 py-2 font-semibold">{t.term}</td>
                    <td className="px-3 py-2">{t.meaning}</td>
                    <td className="px-3 py-2 text-[var(--text-secondary)]">{t.mapping}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Modal>

      {toastMsg && (
        <div
          role="status"
          aria-live="polite"
          className="fixed bottom-5 right-5 z-50 rounded-xl border border-[var(--border-strong)] bg-[var(--bg-surface)] px-4 py-2.5 text-xs font-medium text-[var(--text-primary)] shadow-[var(--shadow-lg)]"
        >
          {toastMsg}
        </div>
      )}
    </div>
  );
}
