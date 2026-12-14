import { api } from "./api.js?v=20261206";
import { initCursorFlow } from "./cursor-flow.js?v=20261206";
import { openGlossaryModal } from "./provenance.js?v=20261206";
import { createBlankDiagram, store } from "./state.js?v=20261206";
import { initThemeToggle } from "./theme.js?v=20261206";
import { escapeHtml, isValidDiagramShape, showToast } from "./utils.js?v=20261206";

const FLOW_STAGES = {
  inputs: {
    title: "1. Inputs & Sources:",
    detail:
      "Add materials, components, grid energy, fuels, or logistics—or pull verified datasets from BAFU-2026 & openLCA databases.",
    formula: "Column j → Technosphere A",
  },
  process: {
    title: "2. Operations & Lifecycle Stages:",
    detail:
      "Connect production, services, customer use, or recycling steps with real-time mass balance and automatic unit conversions.",
    formula: "a_ij = flow_ij / ref_product_j",
  },
  product: {
    title: "3. System Boundary & Functional Unit:",
    detail:
      "Define any delivered functional unit (mass, volume, energy, distance, or count) and switch Cradle-to-Gate, Gate-to-Gate, or Cradle-to-Grave views.",
    formula: "Demand Vector f = [FU amount]",
  },
  matrix: {
    title: "4. Audit-Ready Matrix Solve:",
    detail:
      "Compute scaling factors, hotspots, Scope 1/2/3 breakdowns, and uncertainty bands—every single cell traces cleanly to your diagram.",
    formula: "s = A⁻¹f · g = Bs · h = Cg",
  },
};

function getBlueprintThumbnailSvg(blueprintId) {
  switch (blueprintId) {
    case "cradle_to_grave":
      return `
        <svg viewBox="0 0 260 110" aria-hidden="true">
          <path d="M24 55 H236" stroke="rgba(183,228,123,0.38)" stroke-width="2" stroke-dasharray="4 4"/>
          <rect x="16" y="38" width="42" height="34" rx="8" fill="#1E7550" stroke="#B7E47B" stroke-width="1.3"/>
          <rect x="76" y="34" width="46" height="42" rx="9" fill="#10231D" stroke="#B7E47B" stroke-width="1.6"/>
          <rect x="140" y="38" width="42" height="34" rx="8" fill="rgba(246,245,239,0.14)" stroke="#F6F5EF" stroke-width="1.3"/>
          <rect x="200" y="38" width="44" height="34" rx="8" fill="rgba(251,113,133,0.18)" stroke="#fb7185" stroke-width="1.3"/>
          <circle cx="37" cy="55" r="4" fill="#B7E47B"/>
          <circle cx="99" cy="55" r="5" fill="#B7E47B"/>
          <circle cx="161" cy="55" r="4" fill="#F6F5EF"/>
          <circle cx="222" cy="55" r="4" fill="#fb7185"/>
        </svg>`;
    case "gate_to_gate":
      return `
        <svg viewBox="0 0 260 110" aria-hidden="true">
          <rect x="70" y="20" width="120" height="70" rx="14" fill="none" stroke="rgba(183,228,123,0.45)" stroke-width="1.4" stroke-dasharray="5 4"/>
          <path d="M26 55 H86 M174 55 H234" stroke="#B7E47B" stroke-width="2"/>
          <rect x="86" y="34" width="88" height="42" rx="10" fill="#1E7550" stroke="#B7E47B" stroke-width="1.6"/>
          <circle cx="130" cy="55" r="6" fill="#B7E47B"/>
        </svg>`;
    case "circular_recycling":
      return `
        <svg viewBox="0 0 260 110" aria-hidden="true">
          <path d="M74 36 H186 C206 36, 206 74, 186 74 H74 C54 74, 54 36, 74 36 Z" fill="none" stroke="rgba(183,228,123,0.52)" stroke-width="2"/>
          <rect x="52" y="24" width="54" height="26" rx="8" fill="#1E7550" stroke="#B7E47B" stroke-width="1.4"/>
          <rect x="154" y="24" width="54" height="26" rx="8" fill="#10231D" stroke="#F6F5EF" stroke-width="1.4"/>
          <rect x="103" y="62" width="54" height="26" rx="8" fill="rgba(183,228,123,0.22)" stroke="#B7E47B" stroke-width="1.4"/>
        </svg>`;
    case "service_operations":
      return `
        <svg viewBox="0 0 260 110" aria-hidden="true">
          <path d="M36 74 C76 32, 126 32, 166 56 S212 72, 230 34" fill="none" stroke="#B7E47B" stroke-width="2"/>
          <circle cx="52" cy="60" r="14" fill="#1E7550" stroke="#B7E47B" stroke-width="1.5"/>
          <circle cx="130" cy="44" r="18" fill="#10231D" stroke="#B7E47B" stroke-width="1.7"/>
          <circle cx="208" cy="54" r="14" fill="rgba(246,245,239,0.16)" stroke="#F6F5EF" stroke-width="1.5"/>
        </svg>`;
    case "blank":
      return `
        <svg viewBox="0 0 260 110" aria-hidden="true">
          <g stroke="rgba(246,245,239,0.12)" stroke-width="1">
            <line x1="20" y1="30" x2="240" y2="30"/><line x1="20" y1="55" x2="240" y2="55"/><line x1="20" y1="80" x2="240" y2="80"/>
            <line x1="65" y1="15" x2="65" y2="95"/><line x1="130" y1="15" x2="130" y2="95"/><line x1="195" y1="15" x2="195" y2="95"/>
          </g>
          <rect x="92" y="37" width="76" height="36" rx="10" fill="rgba(183,228,123,0.14)" stroke="#B7E47B" stroke-width="1.5" stroke-dasharray="4 3"/>
          <path d="M130 48 V62 M123 55 H137" stroke="#B7E47B" stroke-width="2" stroke-linecap="round"/>
        </svg>`;
    default:
      return `
        <svg viewBox="0 0 260 110" aria-hidden="true">
          <path d="M40 34 L120 55 M40 76 L120 55 M140 55 L218 55" stroke="#B7E47B" stroke-width="2"/>
          <rect x="24" y="22" width="44" height="24" rx="7" fill="#1E7550" stroke="#B7E47B" stroke-width="1.4"/>
          <rect x="24" y="64" width="44" height="24" rx="7" fill="#1E7550" stroke="#B7E47B" stroke-width="1.4"/>
          <rect x="104" y="36" width="54" height="38" rx="9" fill="#10231D" stroke="#B7E47B" stroke-width="1.7"/>
          <rect x="192" y="40" width="44" height="30" rx="8" fill="rgba(246,245,239,0.14)" stroke="#F6F5EF" stroke-width="1.4"/>
        </svg>`;
  }
}

function dataStatusBadge(entry) {
  const labels = {
    published: "Published source",
    synthetic: "Synthetic demo",
    structural: "Structural scaffold",
  };
  const label = labels[String(entry?.data_status || "").toLowerCase()];
  if (!label) return "";
  return `<span class="el-badge" title="Data status: ${label}">${escapeHtml(label)}</span>`;
}

function getTemplateThumbnailSvg(tmpl) {
  const id = String(tmpl?.id || tmpl?.name || "").toLowerCase();
  const isEnergy = /solar|wind|power|grid|electric|battery|hydrogen/.test(id);
  const isChem = /ammonia|urea|polymer|plastic|cement|steel|chemical/.test(id);
  const accent = isEnergy ? "#B7E47B" : isChem ? "#F6F5EF" : "#6ee7b7";
  return `
    <svg viewBox="0 0 260 110" aria-hidden="true">
      <defs>
        <linearGradient id="tgrad-${escapeHtml(id.replace(/[^a-z0-9]/g, "") || "x")}" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stop-color="#1E7550" stop-opacity="0.5"/>
          <stop offset="100%" stop-color="${accent}" stop-opacity="0.18"/>
        </linearGradient>
      </defs>
      <path d="M22 76 Q 76 28, 130 56 T 238 38" fill="none" stroke="${accent}" stroke-width="2" stroke-opacity="0.72"/>
      <rect x="30" y="34" width="52" height="42" rx="10" fill="url(#tgrad-${escapeHtml(id.replace(/[^a-z0-9]/g, "") || "x")})" stroke="${accent}" stroke-width="1.4"/>
      <rect x="106" y="28" width="52" height="54" rx="10" fill="#10231D" stroke="#B7E47B" stroke-width="1.6"/>
      <rect x="182" y="36" width="48" height="38" rx="10" fill="rgba(246,245,239,0.12)" stroke="#F6F5EF" stroke-width="1.4"/>
      <circle cx="56" cy="55" r="4.5" fill="${accent}"/>
      <circle cx="132" cy="55" r="5.5" fill="#B7E47B"/>
      <circle cx="206" cy="55" r="4.5" fill="#F6F5EF"/>
    </svg>`;
}

function initHeroSlideshow() {
  const hero = document.getElementById("hero");
  const sliderControls = hero?.querySelector(".hero-slider-controls");
  const slides = Array.from(document.querySelectorAll(".hero-slide[data-slide-index]"));
  const copies = Array.from(document.querySelectorAll(".hero-slide-copy[data-copy-index]"));
  const dots = Array.from(document.querySelectorAll(".hero-dot[data-goto-slide]"));
  const prevBtn = document.getElementById("btn-hero-prev");
  const nextBtn = document.getElementById("btn-hero-next");
  if (!hero || !slides.length) return;

  const reducedMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches;
  let current = 0;
  let timer = null;
  let hoveredControls = false;

  function showSlide(nextIdx) {
    const idx = ((nextIdx % slides.length) + slides.length) % slides.length;
    current = idx;

    slides.forEach((s, i) => {
      s.classList.remove("is-active");
      if (i === idx) {
        void s.offsetWidth;
        s.classList.add("is-active");
      }
    });
    copies.forEach((c, i) => {
      const active = i === idx;
      c.classList.toggle("is-active", active);
      c.setAttribute("aria-hidden", active ? "false" : "true");
    });
    dots.forEach((d, i) => {
      d.classList.remove("is-active");
      d.setAttribute("aria-selected", i === idx ? "true" : "false");
    });
    const activeDot = dots[idx];
    if (activeDot) {
      void activeDot.offsetWidth;
      activeDot.classList.add("is-active");
    }
  }

  function startAutoplay() {
    if (reducedMotion || hoveredControls || document.hidden || timer) return;
    timer = window.setInterval(() => {
      showSlide(current + 1);
    }, 5000);
  }

  function stopAutoplay() {
    if (timer) {
      window.clearInterval(timer);
      timer = null;
    }
  }

  function restartAutoplay() {
    hoveredControls = false;
    hero.classList.remove("is-paused");
    stopAutoplay();
    startAutoplay();
  }

  prevBtn?.addEventListener("click", () => {
    showSlide(current - 1);
    restartAutoplay();
  });

  nextBtn?.addEventListener("click", () => {
    showSlide(current + 1);
    restartAutoplay();
  });

  dots.forEach((dot) => {
    dot.addEventListener("click", () => {
      showSlide(Number(dot.dataset.gotoSlide || 0));
      restartAutoplay();
    });
  });

  // Only pause while directly hovering the tiny slide dots/arrows so resting
  // the mouse over the full-screen hero canvas never freezes the slideshow.
  sliderControls?.addEventListener("mouseenter", () => {
    hoveredControls = true;
    hero.classList.add("is-paused");
    stopAutoplay();
  });

  sliderControls?.addEventListener("mouseleave", () => {
    hoveredControls = false;
    hero.classList.remove("is-paused");
    startAutoplay();
  });

  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      stopAutoplay();
    } else {
      startAutoplay();
    }
  });

  hero.addEventListener("keydown", (e) => {
    if (e.key === "ArrowRight") {
      showSlide(current + 1);
      restartAutoplay();
    } else if (e.key === "ArrowLeft") {
      showSlide(current - 1);
      restartAutoplay();
    }
  });

  let touchStartX = null;
  hero.addEventListener(
    "touchstart",
    (e) => {
      touchStartX = e.touches?.[0]?.clientX ?? null;
    },
    { passive: true }
  );
  hero.addEventListener(
    "touchend",
    (e) => {
      if (touchStartX === null) return;
      const dx = (e.changedTouches?.[0]?.clientX ?? touchStartX) - touchStartX;
      touchStartX = null;
      if (Math.abs(dx) > 45) {
        showSlide(dx < 0 ? current + 1 : current - 1);
        restartAutoplay();
      }
    },
    { passive: true }
  );

  showSlide(0);
  startAutoplay();
}

function initNavigation() {
  const nav = document.getElementById("site-nav");
  const navLinks = Array.from(document.querySelectorAll(".site-nav-item[data-nav-target]"));
  const sections = Array.from(document.querySelectorAll("section[data-nav-tone]"));
  const mobileBtn = document.getElementById("btn-mobile-menu");
  const drawer = document.getElementById("mobile-drawer");

  function closeDrawer() {
    if (!drawer || !mobileBtn) return;
    drawer.classList.remove("is-open");
    drawer.setAttribute("aria-hidden", "true");
    mobileBtn.setAttribute("aria-expanded", "false");
  }

  mobileBtn?.addEventListener("click", () => {
    const open = !drawer.classList.contains("is-open");
    drawer.classList.toggle("is-open", open);
    drawer.setAttribute("aria-hidden", open ? "false" : "true");
    mobileBtn.setAttribute("aria-expanded", open ? "true" : "false");
  });

  drawer?.querySelectorAll("a, button").forEach((el) => {
    el.addEventListener("click", closeDrawer);
  });

  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeDrawer();
  });

  function updateNavOnScroll() {
    if (!nav) return;
    const scrolled = window.scrollY > 32;
    nav.classList.toggle("is-scrolled", scrolled);

    const probeY = 36;
    let activeSection = sections[0];
    for (const sec of sections) {
      const rect = sec.getBoundingClientRect();
      if (rect.top <= probeY && rect.bottom > probeY) {
        activeSection = sec;
        break;
      }
    }

    if (activeSection) {
      const onLight = scrolled && activeSection.dataset.navTone === "light";
      nav.classList.toggle("is-on-light", onLight);

      const id = activeSection.id;
      const mapped =
        id === "introduction" || id === "pipeline"
          ? "hero"
          : id === "features"
            ? "how-it-works"
            : id === "knowledge"
              ? "starter-templates"
              : id === "cta"
                ? "desktop-app"
                : id;

      navLinks.forEach((link) => {
        link.classList.toggle("is-active", link.dataset.navTarget === mapped);
      });
    }
  }

  let ticking = false;
  window.addEventListener(
    "scroll",
    () => {
      if (ticking) return;
      ticking = true;
      window.requestAnimationFrame(() => {
        updateNavOnScroll();
        ticking = false;
      });
    },
    { passive: true }
  );
  updateNavOnScroll();
}

function initScrollReveals() {
  const items = Array.from(document.querySelectorAll(".reveal"));
  if (!items.length) return;

  const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches;
  if (reduced || typeof IntersectionObserver === "undefined") {
    items.forEach((el) => el.classList.add("is-visible"));
    return;
  }

  function revealVisibleOrPassed() {
    const cutoff = window.innerHeight + 160;
    for (const el of items) {
      if (el.classList.contains("is-visible")) continue;
      const rect = el.getBoundingClientRect();
      if (rect.top <= cutoff) {
        el.classList.add("is-visible");
      }
    }
  }

  const observer = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add("is-visible");
          observer.unobserve(entry.target);
        }
      });
    },
    { threshold: 0.01, rootMargin: "0px 0px 180px 0px" }
  );

  items.forEach((el) => observer.observe(el));
  revealVisibleOrPassed();

  let scrollRaf = false;
  window.addEventListener(
    "scroll",
    () => {
      if (scrollRaf) return;
      scrollRaf = true;
      window.requestAnimationFrame(() => {
        revealVisibleOrPassed();
        scrollRaf = false;
      });
    },
    { passive: true }
  );
  window.addEventListener("resize", revealVisibleOrPassed, { passive: true });
  window.addEventListener("hashchange", () => window.setTimeout(revealVisibleOrPassed, 60));

  // Ensure jump links reveal target section content immediately.
  document.querySelectorAll('a[href^="#"]').forEach((anchor) => {
    anchor.addEventListener("click", () => {
      const targetId = anchor.getAttribute("href")?.slice(1);
      const targetEl = targetId ? document.getElementById(targetId) : null;
      if (targetEl) {
        targetEl.querySelectorAll(".reveal").forEach((r) => r.classList.add("is-visible"));
      }
      window.setTimeout(revealVisibleOrPassed, 120);
    });
  });
}

function initFaqAccordion() {
  const items = Array.from(document.querySelectorAll(".faq-item"));
  items.forEach((item) => {
    const trigger = item.querySelector(".faq-trigger");
    trigger?.addEventListener("click", () => {
      const opening = !item.classList.contains("is-open");
      items.forEach((other) => {
        other.classList.remove("is-open");
        other.querySelector(".faq-trigger")?.setAttribute("aria-expanded", "false");
      });
      if (opening) {
        item.classList.add("is-open");
        trigger.setAttribute("aria-expanded", "true");
      }
    });
  });
}

function initExamplesCarousel() {
  const carousel = document.getElementById("template-grid");
  const prevBtn = document.getElementById("btn-examples-prev");
  const nextBtn = document.getElementById("btn-examples-next");
  if (!carousel) return;

  prevBtn?.addEventListener("click", () => {
    carousel.scrollBy({ left: -370, behavior: "smooth" });
  });
  nextBtn?.addEventListener("click", () => {
    carousel.scrollBy({ left: 370, behavior: "smooth" });
  });
}

function initHeroFlowPreview() {
  const tabs = Array.from(document.querySelectorAll("[data-flow-stage].hero-flow-tab"));
  const nodes = Array.from(document.querySelectorAll("[data-flow-stage].hero-flow-node"));
  const eqRows = Array.from(document.querySelectorAll("[data-eq-stage]"));
  const descEl = document.getElementById("hero-flow-description");
  const formulaEl = document.getElementById("hero-flow-formula");
  if (!tabs.length || !descEl || !formulaEl) return;

  function setStage(stageKey) {
    const info = FLOW_STAGES[stageKey] || FLOW_STAGES.inputs;
    tabs.forEach((tab) => {
      const active = tab.dataset.flowStage === stageKey;
      tab.classList.toggle("is-active", active);
      tab.setAttribute("aria-selected", active ? "true" : "false");
    });
    nodes.forEach((node) => {
      const matches = node.dataset.flowStage === stageKey;
      node.classList.toggle("is-dimmed", !matches);
    });
    eqRows.forEach((row) => {
      row.classList.toggle("is-highlighted", row.dataset.eqStage === stageKey);
    });

    descEl.innerHTML = "";
    const strong = document.createElement("strong");
    strong.textContent = info.title + " ";
    descEl.append(strong, document.createTextNode(info.detail));
    formulaEl.textContent = info.formula;
  }

  tabs.forEach((tab) => {
    tab.addEventListener("click", () => setStage(tab.dataset.flowStage));
  });
  nodes.forEach((node) => {
    node.addEventListener("click", () => setStage(node.dataset.flowStage));
  });

  setStage("inputs");
}

function initLandingGlossary() {
  const handleOpen = () => openGlossaryModal();
  document.getElementById("btn-landing-glossary")?.addEventListener("click", handleOpen);
  document.getElementById("btn-knowledge-glossary")?.addEventListener("click", handleOpen);
  document.getElementById("btn-footer-glossary")?.addEventListener("click", handleOpen);
  document.getElementById("btn-mobile-glossary")?.addEventListener("click", handleOpen);
}

function renderBlueprintCards(grid, statusEl, blueprints) {
  if (!grid) return;
  if (statusEl) {
    statusEl.textContent = `${blueprints.length + 1} starting structures ready`;
  }

  const orderedIds = [
    "cradle_to_gate",
    "cradle_to_grave",
    "gate_to_gate",
    "circular_recycling",
    "service_operations",
  ];
  const sorted = [...blueprints].sort((a, b) => {
    const ia = orderedIds.indexOf(a.id);
    const ib = orderedIds.indexOf(b.id);
    return (ia === -1 ? 99 : ia) - (ib === -1 ? 99 : ib);
  });

  const cardsHtml = sorted
    .map((bp) => {
      const fu = bp.diagram.project.functional_unit;
      const scopeLabel = (bp.diagram.project.scope || "all").replace(/_/g, "-");
      return `
        <article class="el-card template-card">
          <div>
            <div class="el-card-visual">${getBlueprintThumbnailSvg(bp.id)}</div>
            <div style="margin-top: 14px; display:flex; gap:6px; flex-wrap:wrap;">
              <span class="el-badge">${escapeHtml(scopeLabel)} · ${escapeHtml(bp.diagram.nodes.length)} steps</span>
              ${dataStatusBadge(bp)}
            </div>
            <h3>${escapeHtml(bp.name.replace(/\s+Structure$/i, ""))}</h3>
            <p>${escapeHtml(bp.description || "Clean generic structure ready for your measured inputs.")}</p>
          </div>
          <div class="el-card-foot">
            <span class="el-mono-pill">FU: ${escapeHtml(fu.amount)} ${escapeHtml(fu.unit)}</span>
            <button class="el-btn el-btn-sm el-btn-emerald" data-open-blueprint="${escapeHtml(bp.id)}" type="button">
              Use Structure →
            </button>
          </div>
        </article>
      `;
    })
    .join("");

  const blankCardHtml = `
    <article class="el-card template-card">
      <div>
        <div class="el-card-visual">${getBlueprintThumbnailSvg("blank")}</div>
        <div style="margin-top: 14px;">
          <span class="el-badge">custom · blank start</span>
        </div>
        <h3>Blank Custom Canvas</h3>
        <p>Start completely clean with a single Main Process and Final Product, then drag any blocks from the Library.</p>
      </div>
      <div class="el-card-foot">
        <span class="el-mono-pill">Minimal canvas</span>
        <button class="el-btn el-btn-sm el-btn-outline-light" id="card-new-blank" type="button">Start Blank →</button>
      </div>
    </article>
  `;

  grid.innerHTML = cardsHtml + blankCardHtml;

  grid.querySelectorAll("[data-open-blueprint]").forEach((btn) => {
    btn.addEventListener("click", () => {
      window.location.href = `/app.html?blueprint=${encodeURIComponent(btn.dataset.openBlueprint)}`;
    });
  });
}

function setDesktopInstallOs(os) {
  const isWin = os === "win";
  const macTab = document.getElementById("tab-install-mac");
  const winTab = document.getElementById("tab-install-win");
  const macSteps = document.getElementById("install-steps-mac");
  const winSteps = document.getElementById("install-steps-win");

  macTab?.classList.toggle("is-active", !isWin);
  winTab?.classList.toggle("is-active", isWin);
  macTab?.setAttribute("aria-selected", String(!isWin));
  winTab?.setAttribute("aria-selected", String(isWin));
  macSteps?.classList.toggle("hidden", isWin);
  winSteps?.classList.toggle("hidden", !isWin);
}

function initDesktopDownloadUi() {
  if (window.ecolensDesktop?.isDesktop) {
    document.querySelectorAll("[data-desktop-hide]").forEach((el) => el.classList.add("hidden"));
    return;
  }
  const macTab = document.getElementById("tab-install-mac");
  const winTab = document.getElementById("tab-install-win");
  macTab?.addEventListener("click", () => setDesktopInstallOs("mac"));
  winTab?.addEventListener("click", () => setDesktopInstallOs("win"));

  const ua = `${navigator.userAgent || ""} ${navigator.platform || ""}`;
  setDesktopInstallOs(/Windows|Win32|Win64|WOW64/i.test(ua) ? "win" : "mac");
}

function _configureDownloadTarget({
  url,
  filename,
  downloadBtn,
  ctaBtn,
  metaEl,
  inlineEl,
  readyLabel,
  readyMeta,
  pendingLabel,
  pendingMeta,
}) {
  if (inlineEl) inlineEl.textContent = filename;

  if (url) {
    const isExternal = /^https?:\/\//i.test(url);
    [downloadBtn, ctaBtn].forEach((link) => {
      if (!link) return;
      link.classList.remove("hidden");
      link.setAttribute("href", url);
      link.setAttribute("download", filename);
      link.removeAttribute("aria-disabled");
      link.removeAttribute("title");
      link.style.opacity = "";
      link.style.pointerEvents = "";
      if (isExternal) {
        link.setAttribute("target", "_blank");
        link.setAttribute("rel", "noopener noreferrer");
      } else {
        link.removeAttribute("target");
        link.removeAttribute("rel");
      }
    });
    if (downloadBtn && readyLabel) {
      const icon = downloadBtn.querySelector("svg");
      downloadBtn.textContent = ` ${readyLabel}`;
      if (icon) downloadBtn.prepend(icon);
    }
    if (metaEl) metaEl.textContent = readyMeta;
    return;
  }

  if (downloadBtn) {
    downloadBtn.setAttribute("href", "#desktop-app");
    downloadBtn.removeAttribute("download");
    downloadBtn.textContent = pendingLabel;
    downloadBtn.setAttribute("aria-disabled", "true");
    downloadBtn.setAttribute("title", pendingMeta);
    downloadBtn.style.opacity = "0.72";
    downloadBtn.style.pointerEvents = "none";
  }
  if (ctaBtn) ctaBtn.classList.add("hidden");
  if (metaEl) metaEl.textContent = pendingMeta;
}

function applyDesktopDownloadConfig(config) {
  if (!config || window.ecolensDesktop?.isDesktop) return;
  const dmgFile = config.desktop_dmg_filename || "EcoLens-0.1.0-arm64.dmg";
  _configureDownloadTarget({
    url: config.desktop_dmg_url || "",
    filename: dmgFile,
    downloadBtn: document.getElementById("btn-download-dmg"),
    ctaBtn: document.getElementById("btn-cta-dmg"),
    metaEl: document.getElementById("dmg-meta-label"),
    inlineEl: document.getElementById("dmg-file-inline"),
    readyLabel: "Download for macOS (.dmg)",
    readyMeta: `macOS Apple Silicon (arm64) · ${dmgFile}`,
    pendingLabel: "macOS (.dmg) Unavailable",
    pendingMeta: `macOS Apple Silicon (arm64) · ${dmgFile} (not uploaded on this host)`,
  });

  const winFile = config.desktop_win_filename || "EcoLens-0.1.0-win-x64.exe";
  _configureDownloadTarget({
    url: config.desktop_win_url || "",
    filename: winFile,
    downloadBtn: document.getElementById("btn-download-win"),
    ctaBtn: document.getElementById("btn-cta-win"),
    metaEl: document.getElementById("win-meta-label"),
    inlineEl: document.getElementById("win-file-inline"),
    readyLabel: "Download for Windows (.exe)",
    readyMeta: `Windows x64 (NSIS) · ${winFile}`,
    pendingLabel: "Windows (.exe) Unavailable",
    pendingMeta: `Windows x64 (NSIS) · ${winFile} (not uploaded on this host)`,
  });
}

async function initLanding() {
  window.__ECOLENS_LANDING_BOOTED__ = true;
  try {
    initThemeToggle();
  } catch {}
  try {
    initCursorFlow();
  } catch {}
  try {
    initNavigation();
    initHeroSlideshow();
    initHeroFlowPreview();
    initLandingGlossary();
    initFaqAccordion();
    initExamplesCarousel();
    initDesktopDownloadUi();
    initScrollReveals();
  } catch {}

  const blueprintGrid = document.getElementById("blueprint-grid");
  const blueprintStatus = document.getElementById("blueprint-status");
  const grid = document.getElementById("template-grid");
  const status = document.getElementById("template-status");
  const flowSubtitle = document.getElementById("hero-flow-subtitle");
  const btnStartLca = document.getElementById("btn-start-lca");
  const btnCtaStart = document.getElementById("btn-cta-start");
  const btnTryDemo = document.getElementById("btn-try-demo");
  const btnBlank = document.getElementById("btn-new-blank");
  const btnResume = document.getElementById("btn-resume-saved");
  const btnImport = document.getElementById("btn-import-landing");
  const btnMobileImport = document.getElementById("btn-mobile-import");
  const fileInput = document.getElementById("landing-file-input");

  let primaryBlueprintId = "cradle_to_gate";

  const saved = store.loadSavedDiagram();
  const pillLabel = document.getElementById("landing-project-pill");
  if (saved?.project?.name && pillLabel) {
    pillLabel.textContent = `Saved Project: ${saved.project.name}`;
  }
  if (!saved) {
    if (btnResume) {
      btnResume.disabled = true;
      btnResume.title = "No saved diagram found in browser storage";
    }
  } else {
    btnResume?.addEventListener("click", () => {
      window.location.href = "/app.html";
    });
  }

  let defaultMethodId = "";
  let defaultUnit = "kg";

  const openBlank = () => {
    const blank = createBlankDiagram(defaultMethodId, defaultUnit);
    store.setDiagram(blank);
    window.location.href = "/app.html";
  };

  const launchPrimaryBlueprint = () => {
    window.location.href = `/app.html?blueprint=${encodeURIComponent(primaryBlueprintId)}`;
  };

  btnStartLca?.addEventListener("click", launchPrimaryBlueprint);
  btnCtaStart?.addEventListener("click", launchPrimaryBlueprint);
  btnTryDemo?.addEventListener("click", launchPrimaryBlueprint);

  document.getElementById("landing-agent-form")?.addEventListener("submit", (e) => {
    e.preventDefault();
    const promptVal = document.getElementById("landing-agent-input")?.value?.trim() || "";
    const noDb = document.getElementById("landing-agent-nodb")?.checked;
    const modeParam = noDb ? "&data_mode=no_database" : "";
    const promptParam = promptVal ? `&prompt=${encodeURIComponent(promptVal)}` : "";
    window.location.href = `/app.html?agent=1${promptParam}${modeParam}`;
  });

  async function fetchLandingPayloads() {
    const calls = [
      api.getBlueprints(),
      api.getTemplates(),
      api.getLibrary("methods"),
      api.getLibrary("units"),
    ];
    let settled = await Promise.allSettled(calls);
    if (settled.every((res) => res.status === "rejected")) {
      await new Promise((resolve) => setTimeout(resolve, 800));
      settled = await Promise.allSettled([
        api.getBlueprints(),
        api.getTemplates(),
        api.getLibrary("methods"),
        api.getLibrary("units"),
      ]);
    }
    const [bpRes, tmplRes, methRes, unitRes] = settled;
    const errors = settled
      .filter((res) => res.status === "rejected")
      .map((res) => res.reason?.message || String(res.reason || "Request failed"));
    if (errors.length === settled.length) {
      throw new Error(errors[0] || "All API requests failed");
    }
    return {
      blueprints: bpRes.status === "fulfilled" ? bpRes.value : [],
      templates: tmplRes.status === "fulfilled" ? tmplRes.value : [],
      methods: methRes.status === "fulfilled" ? methRes.value : [],
      units: unitRes.status === "fulfilled" ? unitRes.value : [],
      partialError: errors.length ? errors[0] : "",
    };
  }

  try {
    const configPromise = api.getConfig().catch(() => null);
    const { blueprints, templates, methods, units, partialError } = await fetchLandingPayloads();
    applyDesktopDownloadConfig(await configPromise);

    if (methods.length) defaultMethodId = methods[0].id;
    if (units.length) defaultUnit = units[0].symbol;
    if (blueprints.length) {
      const preferredBp = blueprints.find((b) => b.id === "cradle_to_gate") || blueprints[0];
      primaryBlueprintId = preferredBp.id;
    }

    renderBlueprintCards(blueprintGrid, blueprintStatus, blueprints);
    blueprintGrid?.querySelector("#card-new-blank")?.addEventListener("click", openBlank);

    if (flowSubtitle) {
      flowSubtitle.textContent = `${blueprints.length} universal starting structures and ${templates.length} worked examples ready — open any structure to customize.`;
    }

    if (status) {
      status.textContent = partialError
        ? `${templates.length} example${templates.length === 1 ? "" : "s"} (${partialError})`
        : `${templates.length} worked example${templates.length === 1 ? "" : "s"}`;
    }

    if (grid) {
      grid.innerHTML = templates
        .map(
          (tmpl) => `
          <article class="el-card template-card">
            <div>
              <div class="el-card-visual">${getTemplateThumbnailSvg(tmpl)}</div>
              <div style="margin-top: 14px; display:flex; gap:6px; flex-wrap:wrap;">
                <span class="el-badge">
                  ${escapeHtml(tmpl.diagram.nodes.length)} steps · ${escapeHtml(tmpl.diagram.edges.length)} flows
                </span>
                ${dataStatusBadge(tmpl)}
              </div>
              <h3>${escapeHtml(tmpl.name)}</h3>
              <p>${escapeHtml(tmpl.description || "Explore this worked example footprint.")}</p>
            </div>
            <div class="el-card-foot">
              <span class="el-mono-pill">
                FU: ${escapeHtml(tmpl.diagram.project.functional_unit.amount)} ${escapeHtml(tmpl.diagram.project.functional_unit.unit)}
              </span>
              <button class="el-btn el-btn-sm el-btn-emerald" data-open-template="${escapeHtml(tmpl.id)}" type="button">
                Open Example →
              </button>
            </div>
          </article>
        `
        )
        .join("");

      grid.querySelectorAll("[data-open-template]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const tmplId = btn.dataset.openTemplate;
          window.location.href = `/app.html?template=${encodeURIComponent(tmplId)}`;
        });
      });
    }
  } catch (err) {
    const isLocalHost = ["localhost", "127.0.0.1", "::1"].includes(window.location.hostname);
    const detail = err?.message || "Unknown API error";
    const hint = isLocalHost
      ? `Start the Python API server (<span class="mono">.venv/bin/python api/index.py</span>) and reload this page.`
      : `Verify <span class="mono">/api/health</span> responds OK and check the deployment Runtime Logs in your Vercel dashboard.`;
    renderBlueprintCards(blueprintGrid, blueprintStatus, []);
    blueprintGrid?.querySelector("#card-new-blank")?.addEventListener("click", openBlank);
    if (blueprintStatus) blueprintStatus.textContent = "API error";
    if (status) status.textContent = "API error";
    if (grid) {
      grid.innerHTML = `
        <div class="el-card" style="min-width: min(520px, 100%);">
          <strong>Could not load structures or examples from API.</strong>
          <p style="margin-top: 6px; color: var(--el-on-light-muted);">
            ${hint}
          </p>
          <p class="el-mono-pill" style="margin-top: 8px;">
            Detail: ${escapeHtml(detail)}
          </p>
        </div>
      `;
    }
  }

  btnBlank?.addEventListener("click", openBlank);
  btnImport?.addEventListener("click", () => fileInput?.click());
  btnMobileImport?.addEventListener("click", () => fileInput?.click());

  fileInput?.addEventListener("change", async () => {
    const file = fileInput.files?.[0];
    if (!file) return;
    try {
      const parsed = JSON.parse(await file.text());
      if (!isValidDiagramShape(parsed)) {
        showToast("Invalid EcoLens diagram JSON structure.");
        fileInput.value = "";
        return;
      }
      store.setDiagram(parsed);
      window.location.href = "/app.html";
    } catch {
      showToast("Invalid JSON file.");
    } finally {
      fileInput.value = "";
    }
  });
}

initLanding();
