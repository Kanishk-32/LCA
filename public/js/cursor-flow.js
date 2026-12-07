/**
 * Natural desktop cursor flow halo, delta-smoothed organic ribbon chain,
 * and glassmorphic spotlight coordinate tracker.
 * Automatically disabled on coarse pointers or prefers-reduced-motion.
 */
export function initCursorFlow() {
  if (typeof window === "undefined" || typeof document === "undefined") return;
  const finePointer = window.matchMedia?.("(pointer: fine)")?.matches;
  const reducedMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches;
  if (!finePointer || reducedMotion) return;

  if (document.getElementById("ecolens-cursor-glow")) return;

  const glow = document.createElement("div");
  glow.id = "ecolens-cursor-glow";
  glow.className = "cursor-flow-glow";

  const ring = document.createElement("div");
  ring.id = "ecolens-cursor-ring";
  ring.className = "cursor-flow-ring";

  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("class", "cursor-flow-svg");
  svg.setAttribute("aria-hidden", "true");

  const defs = document.createElementNS(ns, "defs");
  const grad = document.createElementNS(ns, "linearGradient");
  grad.setAttribute("id", "cursor-flow-grad");
  grad.setAttribute("x1", "0%");
  grad.setAttribute("y1", "0%");
  grad.setAttribute("x2", "100%");
  grad.setAttribute("y2", "0%");

  const stop1 = document.createElementNS(ns, "stop");
  stop1.setAttribute("offset", "0%");
  stop1.setAttribute("stop-color", "#8b5cf6");
  stop1.setAttribute("stop-opacity", "0");

  const stop2 = document.createElementNS(ns, "stop");
  stop2.setAttribute("offset", "45%");
  stop2.setAttribute("stop-color", "#a78bfa");
  stop2.setAttribute("stop-opacity", "0.26");

  const stop3 = document.createElementNS(ns, "stop");
  stop3.setAttribute("offset", "100%");
  stop3.setAttribute("stop-color", "#f6b26b");
  stop3.setAttribute("stop-opacity", "0.48");

  grad.append(stop1, stop2, stop3);
  defs.appendChild(grad);

  const auraPath = document.createElementNS(ns, "path");
  auraPath.setAttribute("fill", "none");
  auraPath.setAttribute("stroke", "url(#cursor-flow-grad)");
  auraPath.setAttribute("stroke-width", "5.5");
  auraPath.setAttribute("stroke-linecap", "round");
  auraPath.setAttribute("stroke-linejoin", "round");

  const corePath = document.createElementNS(ns, "path");
  corePath.setAttribute("fill", "none");
  corePath.setAttribute("stroke", "url(#cursor-flow-grad)");
  corePath.setAttribute("stroke-width", "1.6");
  corePath.setAttribute("stroke-linecap", "round");
  corePath.setAttribute("stroke-linejoin", "round");

  svg.append(defs, auraPath, corePath);
  document.body.append(glow, svg, ring);

  const trailLen = 12;
  const points = Array.from({ length: trailLen }, () => ({ x: -120, y: -120 }));
  let targetX = -120;
  let targetY = -120;
  let prevTargetX = -120;
  let prevTargetY = -120;
  let smoothedSpeed = 0;
  let ringScale = 1;
  let visible = false;
  let isDragging = false;
  let isInteractiveHover = false;
  let lastMoveTime = 0;
  let lastFrameTime = performance.now();
  let activeSpotlight = null;
  let rafId = null;

  function scheduleFrame() {
    if (rafId !== null) return;
    lastFrameTime = performance.now();
    rafId = window.requestAnimationFrame(frame);
  }

  const INTERACTIVE_SELECTOR =
    "a, button, .card-interactive, .template-card, .hero-flow-tab, [role='button']";
  const DRAG_SELECTOR = ".flow-node, .port, #canvas-viewport";

  function clearSpotlight() {
    if (!activeSpotlight) return;
    activeSpotlight.style.removeProperty("--mx");
    activeSpotlight.style.removeProperty("--my");
    activeSpotlight = null;
  }

  window.addEventListener(
    "mousemove",
    (e) => {
      targetX = e.clientX;
      targetY = e.clientY;
      lastMoveTime = performance.now();

      if (!visible) {
        for (const p of points) {
          p.x = targetX;
          p.y = targetY;
        }
        prevTargetX = targetX;
        prevTargetY = targetY;
        visible = true;
      }
      scheduleFrame();

      const targetEl = e.target instanceof Element ? e.target : null;
      isInteractiveHover = Boolean(targetEl?.closest(INTERACTIVE_SELECTOR));

      const card = targetEl?.closest(".glass-spotlight") || null;
      if (card !== activeSpotlight) {
        clearSpotlight();
        activeSpotlight = card;
      }
      if (activeSpotlight) {
        const rect = activeSpotlight.getBoundingClientRect();
        activeSpotlight.style.setProperty("--mx", `${(e.clientX - rect.left).toFixed(1)}px`);
        activeSpotlight.style.setProperty("--my", `${(e.clientY - rect.top).toFixed(1)}px`);
      }
    },
    { passive: true }
  );

  window.addEventListener(
    "pointerdown",
    (e) => {
      const targetEl = e.target instanceof Element ? e.target : null;
      if (targetEl?.closest(DRAG_SELECTOR)) {
        isDragging = true;
      }
    },
    { passive: true }
  );

  const endDrag = () => {
    isDragging = false;
  };
  window.addEventListener("pointerup", endDrag, { passive: true });
  window.addEventListener("pointercancel", endDrag, { passive: true });

  document.addEventListener("mouseleave", () => {
    visible = false;
    isDragging = false;
    isInteractiveHover = false;
    clearSpotlight();
    glow.style.opacity = "0";
    ring.style.opacity = "0";
    auraPath.setAttribute("d", "");
    corePath.setAttribute("d", "");
  });

  function buildCurve(pts) {
    let d = `M ${pts[trailLen - 1].x.toFixed(1)} ${pts[trailLen - 1].y.toFixed(1)}`;
    for (let i = trailLen - 2; i >= 1; i -= 1) {
      const xc = ((pts[i + 1].x + pts[i].x) * 0.5).toFixed(1);
      const yc = ((pts[i + 1].y + pts[i].y) * 0.5).toFixed(1);
      d += ` Q ${pts[i + 1].x.toFixed(1)} ${pts[i + 1].y.toFixed(1)}, ${xc} ${yc}`;
    }
    const lastMidX = ((pts[1].x + pts[0].x) * 0.5).toFixed(1);
    const lastMidY = ((pts[1].y + pts[0].y) * 0.5).toFixed(1);
    d += ` Q ${pts[1].x.toFixed(1)} ${pts[1].y.toFixed(1)}, ${lastMidX} ${lastMidY}`;
    d += ` L ${pts[0].x.toFixed(1)} ${pts[0].y.toFixed(1)}`;
    return d;
  }

  function frame(now) {
    rafId = null;
    const dt = Math.min(0.05, Math.max(0.004, (now - lastFrameTime) / 1000));
    lastFrameTime = now;

    if (!visible) return;
    {
      // Frame-rate independent exponential smoothing (consistent at 60Hz and 120Hz)
      const headAlpha = 1 - Math.exp(-18 * dt);
      points[0].x += (targetX - points[0].x) * headAlpha;
      points[0].y += (targetY - points[0].y) * headAlpha;

      const stepDx = targetX - prevTargetX;
      const stepDy = targetY - prevTargetY;
      prevTargetX = targetX;
      prevTargetY = targetY;

      const instSpeed = Math.hypot(stepDx, stepDy) / Math.max(dt * 60, 0.25);
      smoothedSpeed += (Math.min(instSpeed, 36) - smoothedSpeed) * (1 - Math.exp(-10 * dt));

      for (let i = 1; i < trailLen; i += 1) {
        const followRate = 24 - i * 0.85;
        const alpha = 1 - Math.exp(-followRate * dt);
        points[i].x += (points[i - 1].x - points[i].x) * alpha;
        points[i].y += (points[i - 1].y - points[i].y) * alpha;
      }

      const activeEl = document.activeElement;
      const activeTag = activeEl?.tagName;
      const isFormFocused =
        activeTag === "INPUT" ||
        activeTag === "TEXTAREA" ||
        activeTag === "SELECT" ||
        activeEl?.getAttribute?.("contenteditable") === "true";

      const dim = isFormFocused || isDragging;
      const idleMs = now - lastMoveTime;
      const trailFade = Math.max(0, 1 - idleMs / 340);

      const targetScale = isInteractiveHover && !dim ? 1.24 : 1;
      ringScale += (targetScale - ringScale) * (1 - Math.exp(-14 * dt));

      glow.style.transform = `translate3d(${points[0].x}px, ${points[0].y}px, 0)`;
      glow.style.opacity = isDragging ? "0.14" : isFormFocused ? "0.24" : "0.78";

      ring.style.transform = `translate3d(${points[0].x}px, ${points[0].y}px, 0) scale(${ringScale.toFixed(3)})`;
      ring.style.opacity = dim ? "0" : String((0.16 + 0.34 * trailFade).toFixed(2));

      const tailSpan = Math.hypot(points[0].x - points[trailLen - 1].x, points[0].y - points[trailLen - 1].y);

      if (!dim && trailFade > 0.02 && tailSpan > 1.5) {
        const d = buildCurve(points);
        const speedNorm = Math.min(1, smoothedSpeed / 18);
        const coreWidth = 1.15 + speedNorm * 1.15;

        auraPath.setAttribute("d", d);
        auraPath.setAttribute("stroke-opacity", (trailFade * (0.14 + speedNorm * 0.14)).toFixed(2));

        corePath.setAttribute("d", d);
        corePath.setAttribute("stroke-width", coreWidth.toFixed(2));
        corePath.setAttribute("stroke-opacity", (trailFade * (0.52 + speedNorm * 0.35)).toFixed(2));
      } else {
        auraPath.setAttribute("d", "");
        corePath.setAttribute("d", "");
      }

      if (idleMs < 420 || tailSpan > 1.0 || Math.hypot(targetX - points[0].x, targetY - points[0].y) > 0.3) {
        scheduleFrame();
      }
    }
  }

  scheduleFrame();
}
