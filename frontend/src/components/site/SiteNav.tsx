import {
  ArrowRight,
  ChevronDown,
  Menu,
  Upload,
  X,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Button, ThemeToggle } from "../../design-system";
import { LeafCursor } from "./LeafCursor";

export type NavActiveKey =
  | "home"
  | "product"
  | "how-it-works"
  | "solutions"
  | "resources"
  | "why-ecolens";

interface NavDropdownItem {
  label: string;
  desc: string;
  href?: string;
  onClick?: () => void;
}

export function SiteNav({
  active = "home",
  transparentHero = false,
  onImportJson,
  onOpenGlossary,
}: {
  active?: NavActiveKey;
  transparentHero?: boolean;
  onImportJson?: () => void;
  onOpenGlossary?: () => void;
}) {
  const [scrolled, setScrolled] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [openMenu, setOpenMenu] = useState<"product" | "solutions" | "resources" | null>(null);
  const navRef = useRef<HTMLElement | null>(null);
  const menuBtnRef = useRef<HTMLButtonElement | null>(null);
  const mobilePanelRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 36);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  useEffect(() => {
    if (!mobileOpen) return;
    const panel = mobilePanelRef.current;
    const menuBtn = menuBtnRef.current;
    const focusables = () => {
      const items = panel
        ? Array.from(
            panel.querySelectorAll<HTMLElement>(
              'a[href], button:not([disabled]), input, select, textarea, [tabindex]:not([tabindex="-1"])',
            ),
          )
        : [];
      if (menuBtn) items.unshift(menuBtn);
      return items;
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        setMobileOpen(false);
        menuBtn?.focus();
        return;
      }
      if (e.key !== "Tab") return;
      const items = focusables();
      if (!items.length) return;
      const first = items[0];
      const last = items[items.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    };
    const mq = window.matchMedia?.("(min-width: 1024px)");
    const onMqChange = (e: MediaQueryListEvent) => {
      if (e.matches) setMobileOpen(false);
    };
    if (mq?.matches) {
      setMobileOpen(false);
      return;
    }
    mq?.addEventListener?.("change", onMqChange);
    document.addEventListener("keydown", onKey);
    const firstLink = panel?.querySelector<HTMLElement>("a[href], button");
    firstLink?.focus();
    return () => {
      document.removeEventListener("keydown", onKey);
      mq?.removeEventListener?.("change", onMqChange);
    };
  }, [mobileOpen]);

  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (navRef.current && !navRef.current.contains(e.target as Node)) {
        setOpenMenu(null);
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpenMenu(null);
        setMobileOpen(false);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    window.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDocClick);
      window.removeEventListener("keydown", onKey);
    };
  }, []);

  const productItems: NavDropdownItem[] = [
    { label: "Platform Overview", desc: "Model → Data → Calculate → Understand architecture", href: "/product/" },
    { label: "Visual Workspace", desc: "Interactive node-and-flow lifecycle canvas", href: "/product/#canvas" },
    { label: "Guided LCA Agent", desc: "5-step structured builder (Hybrid & No-DB modes)", href: "/app.html?agent=1" },
    { label: "Database Explorer", desc: "Local EcoSpold v1 & openLCA process index", href: "/product/#databases" },
    { label: "Results & Matrix Math", desc: "Hotspots, Scope 1/2/3, Sankey & s = A⁻¹f proof", href: "/product/#results" },
  ];

  const solutionsItems: NavDropdownItem[] = [
    { label: "All Solutions Overview", desc: "Illustrative sector workflows & boundary patterns", href: "/use-cases/" },
    { label: "Manufacturing Operations", desc: "Gate-to-gate and plant thermal/power optimization", href: "/use-cases/" },
    { label: "Materials & Chemicals", desc: "Feedstock chemistry, co-products & mass balance", href: "/use-cases/" },
    { label: "Energy & Grid Systems", desc: "Renewable vs. regional electricity grid mix modelling", href: "/use-cases/" },
    { label: "Circularity & Recycling", desc: "Avoided-burden credits & closed-loop recovery", href: "/use-cases/" },
  ];

  const resourcesItems: NavDropdownItem[] = [
    { label: "Starting Structures", desc: "Universal cradle, gate, circular & service scaffolds", href: "/structures/" },
    { label: "Worked Examples", desc: "Complete reference LCA diagrams ready to inspect", href: "/examples/" },
    { label: "Scientific Methodology", desc: "Units, balance gates & LCIA method foundations", href: "/methodology/" },
    { label: "Learn & Glossary", desc: "LCA modeling guides & live terminology dictionary", href: "/learn/" },
    ...(onOpenGlossary
      ? [{ label: "Quick Glossary Modal", desc: "Open definitions without leaving the landing page", onClick: onOpenGlossary }]
      : []),
    { label: "Desktop Application", desc: "Standalone macOS (.dmg) & Windows (.exe) builds", href: "/desktop/" },
  ];

  const isHeroOverlay = transparentHero && !scrolled;

  const headerBgClass = isHeroOverlay
    ? "border-b border-white/[0.08] bg-[#040E08]/[0.96] dark:bg-[#030812]/[0.96] text-[#F3F5EF] transition-colors duration-700"
    : "border-b border-[var(--border)] bg-[var(--bg-surface)]/[0.98] text-[var(--text-primary)] shadow-sm transition-colors duration-300";

  const linkClass = (isAct: boolean) =>
    `inline-flex items-center gap-1 whitespace-nowrap rounded-lg px-2 py-1.5 text-xs font-medium transition-colors cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)] ${
      isHeroOverlay
        ? isAct
          ? "text-[#B7E47B] font-semibold"
          : "text-[#DCE5D9] hover:text-white"
        : isAct
          ? "text-[var(--brand)] dark:text-[#B7E47B] font-semibold"
          : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
    }`;

  const renderDropdown = (
    key: "product" | "solutions" | "resources",
    label: string,
    items: NavDropdownItem[],
    isAct: boolean,
  ) => (
    <div
      className="relative"
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node | null)) {
          setOpenMenu((cur) => (cur === key ? null : cur));
        }
      }}
    >
      <button
        type="button"
        aria-haspopup="menu"
        aria-expanded={openMenu === key}
        onClick={() => setOpenMenu((cur) => (cur === key ? null : key))}
        className={linkClass(isAct)}
      >
        <span>{label}</span>
        <ChevronDown className={`h-3.5 w-3.5 transition-transform duration-150 ${openMenu === key ? "rotate-180" : ""}`} />
      </button>
      {openMenu === key && (
        <div
          role="menu"
          className="absolute left-0 top-full z-50 mt-2 w-72 rounded-2xl border border-[var(--border-strong)] bg-[var(--bg-surface)] p-2 text-[var(--text-primary)] shadow-[var(--shadow-lg)]"
        >
          {items.map((item) =>
            item.href ? (
              <a
                key={item.label}
                role="menuitem"
                href={item.href}
                onClick={() => setOpenMenu(null)}
                className="block rounded-xl px-3 py-2 transition-colors hover:bg-[var(--bg-elevated)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]"
              >
                <div className="text-xs font-semibold text-[var(--text-primary)]">{item.label}</div>
                <div className="mt-0.5 text-[11px] leading-snug text-[var(--text-secondary)]">{item.desc}</div>
              </a>
            ) : (
              <button
                key={item.label}
                role="menuitem"
                type="button"
                onClick={() => {
                  setOpenMenu(null);
                  item.onClick?.();
                }}
                className="block w-full rounded-xl px-3 py-2 text-left transition-colors hover:bg-[var(--bg-elevated)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)] cursor-pointer"
              >
                <div className="text-xs font-semibold text-[var(--text-primary)]">{item.label}</div>
                <div className="mt-0.5 text-[11px] leading-snug text-[var(--text-secondary)]">{item.desc}</div>
              </button>
            ),
          )}
        </div>
      )}
    </div>
  );

  return (
    <>
      <a href="#main-content" className="skip-link">
        Skip to main content
      </a>
      <header ref={navRef} className={`sticky top-0 z-40 transition-colors duration-200 ${headerBgClass}`}>
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-3 px-4 sm:px-6">
        <a
          href="/index.html"
          className="flex items-center gap-2.5 rounded-lg font-[var(--font-display)] text-sm font-bold tracking-tight focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]"
        >
          <span className="site-brand-mark inline-flex h-8 w-8 items-center justify-center rounded-xl border border-[rgba(190,215,190,0.22)] bg-[#101A14] p-1">
            <img src="/assets/logo-64.png" alt="EcoLens logo" width="24" height="24" className="h-full w-full object-contain" />
          </span>
          <span>EcoLens</span>
        </a>

        <nav className="hidden lg:flex items-center gap-2" aria-label="Primary navigation">
          {renderDropdown("product", "Product", productItems, active === "product")}
          <a
            href="/how-it-works/"
            aria-current={active === "how-it-works" ? "page" : undefined}
            className={linkClass(active === "how-it-works")}
          >
            How It Works
          </a>
          {renderDropdown("solutions", "Solutions", solutionsItems, active === "solutions")}
          {renderDropdown("resources", "Resources", resourcesItems, active === "resources")}
          <a
            href="/why-ecolens.html"
            aria-current={active === "why-ecolens" ? "page" : undefined}
            className={linkClass(active === "why-ecolens")}
          >
            Why EcoLens
          </a>
        </nav>

        <div className="flex items-center gap-2">
          <ThemeToggle onDarkHeader={isHeroOverlay} />
          {onImportJson && (
            <span className="hidden sm:inline-flex">
              <Button
                id="btn-import-landing"
                variant="secondary"
                size="sm"
                className={
                  isHeroOverlay ? "!bg-[#101A14]/85 !text-[#F3F5EF] !border-[rgba(190,215,190,0.24)]" : ""
                }
                onClick={onImportJson}
              >
                <Upload className="h-3.5 w-3.5" />
                <span>Import JSON</span>
              </Button>
            </span>
          )}
          <a href="/app.html" className="hidden sm:inline-flex">
            <Button variant="lime" size="sm">
              <span>Launch Workspace</span>
              <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          </a>
          <button
            ref={menuBtnRef}
            id="btn-mobile-menu"
            type="button"
            onClick={() => setMobileOpen((v) => !v)}
            aria-label="Toggle navigation menu"
            aria-expanded={mobileOpen}
            aria-controls="mobile-nav"
            className={`lg:hidden inline-flex h-8 w-8 items-center justify-center rounded-lg border cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)] ${
              isHeroOverlay
                ? "border-white/20 bg-[#101A14]/85 text-[#F3F5EF]"
                : "border-[var(--border)] bg-[var(--bg-elevated)] text-[var(--text-primary)]"
            }`}
          >
            {mobileOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
          </button>
        </div>
      </div>

      {mobileOpen && (
        <div
          ref={mobilePanelRef}
          id="mobile-nav"
          className="lg:hidden border-t border-[var(--border)] bg-[var(--bg-surface)] px-4 py-4 text-[var(--text-primary)] grid gap-2.5 text-sm shadow-xl"
        >
          <a href="/index.html" onClick={() => setMobileOpen(false)} className="rounded-lg font-medium py-1 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]">
            Home
          </a>
          <a href="/product/" onClick={() => setMobileOpen(false)} className="rounded-lg py-1 text-[var(--text-secondary)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]">
            Product Architecture
          </a>
          <a href="/how-it-works/" onClick={() => setMobileOpen(false)} className="rounded-lg py-1 text-[var(--text-secondary)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]">
            How It Works
          </a>
          <a href="/use-cases/" onClick={() => setMobileOpen(false)} className="rounded-lg py-1 text-[var(--text-secondary)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]">
            Solutions &amp; Use Cases
          </a>
          <a href="/structures/" onClick={() => setMobileOpen(false)} className="rounded-lg py-1 text-[var(--text-secondary)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]">
            Starting Structures
          </a>
          <a href="/examples/" onClick={() => setMobileOpen(false)} className="rounded-lg py-1 text-[var(--text-secondary)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]">
            Worked Examples
          </a>
          <a href="/why-ecolens.html" onClick={() => setMobileOpen(false)} className="rounded-lg py-1 font-semibold text-[var(--brand)] dark:text-[#B7E47B] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]">
            Why EcoLens
          </a>
          <a href="/desktop/" data-desktop-hide onClick={() => setMobileOpen(false)} className="rounded-lg py-1 text-[var(--text-secondary)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]">
            Desktop Application
          </a>
          {onOpenGlossary && (
            <button
              id="btn-mobile-glossary"
              type="button"
              onClick={() => {
                setMobileOpen(false);
                onOpenGlossary();
              }}
              className="rounded-lg py-1 text-left text-[var(--text-secondary)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)] cursor-pointer"
            >
              LCA Glossary
            </button>
          )}
          <div className="flex flex-wrap gap-2 pt-2 border-t border-[var(--border)]">
            {onImportJson && (
              <Button
                id="btn-mobile-import"
                variant="secondary"
                size="sm"
                onClick={() => {
                  setMobileOpen(false);
                  onImportJson();
                }}
              >
                Import JSON
              </Button>
            )}
            <a href="/app.html" className="flex-1" onClick={() => setMobileOpen(false)}>
              <Button variant="lime" size="sm" className="w-full">
                Launch Workspace →
              </Button>
            </a>
          </div>
        </div>
      )}
      <LeafCursor />
    </header>
    </>
  );
}
