import { useEffect, useRef } from "react";
import { createPortal } from "react-dom";

/**
 * Minimal Leaf Pointer custom cursor with trailing emerald halo and pooled click ripple.
 * Automatically mounts ONLY on front marketing/info routes (never on /app.html workspace canvas)
 * and uses zero CPU whenever the pointer rests idle.
 */
export function LeafCursor() {
  const pointerRef = useRef<HTMLDivElement | null>(null);
  const auraRef = useRef<HTMLDivElement | null>(null);
  const rippleARef = useRef<HTMLDivElement | null>(null);
  const rippleBRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (typeof window === "undefined") return;
    if (/\/app\.html$/i.test(window.location.pathname)) return;
    // Skip touch-only devices while still activating on desktop & Linux headless CI (where headless reports pointer: none)
    const isCoarseOnly =
      Boolean(window.matchMedia?.("(pointer: coarse)")?.matches) &&
      !window.matchMedia?.("(any-pointer: fine)")?.matches;
    if (isCoarseOnly) return;
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches) return;

    const ptr = pointerRef.current;
    const aura = auraRef.current;
    const rA = rippleARef.current;
    const rB = rippleBRef.current;
    if (!ptr || !aura || !rA || !rB) return;

    const root = document.documentElement;
    root.classList.add("has-leaf-cursor");

    let targetX = -120;
    let targetY = -120;
    let auraX = -120;
    let auraY = -120;
    let visible = false;
    let hoveringInteractive = false;
    let hoveringText = false;
    let rafId = 0;
    let rippleFlip = false;

    const updateAuraVisual = () => {
      if (!visible || hoveringText) {
        ptr.style.opacity = "0";
        aura.style.opacity = "0";
        return;
      }
      ptr.style.opacity = "1";
      aura.style.opacity = hoveringInteractive ? "0.95" : "0.62";
      ptr.dataset.hover = hoveringInteractive ? "1" : "0";
      aura.dataset.hover = hoveringInteractive ? "1" : "0";
    };

    const tickAura = () => {
      rafId = 0;
      const dx = targetX - auraX;
      const dy = targetY - auraY;
      if (Math.abs(dx) < 0.25 && Math.abs(dy) < 0.25) {
        auraX = targetX;
        auraY = targetY;
        aura.style.transform = `translate3d(${auraX}px, ${auraY}px, 0)`;
        return;
      }
      auraX += dx * 0.22;
      auraY += dy * 0.22;
      aura.style.transform = `translate3d(${auraX}px, ${auraY}px, 0)`;
      rafId = window.requestAnimationFrame(tickAura);
    };

    const onMove = (e: PointerEvent) => {
      if (e.pointerType && e.pointerType !== "mouse") {
        root.classList.remove("has-leaf-cursor");
        visible = false;
        updateAuraVisual();
        return;
      }
      root.classList.add("has-leaf-cursor");
      targetX = e.clientX;
      targetY = e.clientY;
      if (!visible) {
        auraX = targetX;
        auraY = targetY;
        aura.style.transform = `translate3d(${auraX}px, ${auraY}px, 0)`;
        visible = true;
      }
      ptr.style.transform = `translate3d(${targetX}px, ${targetY}px, 0)`;

      const el = e.target as Element | null;
      hoveringText = Boolean(el?.closest("input, textarea, select, [contenteditable='true'], .no-leaf-cursor"));
      hoveringInteractive =
        !hoveringText && Boolean(el?.closest("a, button, summary, label, [role='button'], [role='tab'], [role='slider']"));
      updateAuraVisual();

      if (!rafId && visible && !hoveringText) {
        rafId = window.requestAnimationFrame(tickAura);
      }
    };

    const onDown = (e: PointerEvent) => {
      if (e.pointerType && e.pointerType !== "mouse") return;
      if (!visible || hoveringText) return;
      const ripple = rippleFlip ? rA : rB;
      rippleFlip = !rippleFlip;
      ripple.style.left = `${e.clientX}px`;
      ripple.style.top = `${e.clientY}px`;
      ripple.classList.remove("is-rippling");
      // Restart CSS animation on the next frame without forcing synchronous layout
      window.requestAnimationFrame(() => {
        ripple.classList.add("is-rippling");
      });
    };

    const onLeave = () => {
      visible = false;
      updateAuraVisual();
    };

    window.addEventListener("pointermove", onMove, { passive: true });
    window.addEventListener("pointerdown", onDown, { passive: true });
    document.addEventListener("mouseleave", onLeave);

    return () => {
      root.classList.remove("has-leaf-cursor");
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerdown", onDown);
      document.removeEventListener("mouseleave", onLeave);
      if (rafId) window.cancelAnimationFrame(rafId);
    };
  }, []);

  if (typeof document === "undefined") return null;
  if (/\/app\.html$/i.test(window.location.pathname)) return null;

  return createPortal(
    <div aria-hidden="true" className="pointer-events-none fixed inset-0 z-[9999] overflow-hidden">
      {/* Trailing Emerald Glow Halo (lightweight CSS ring synced on mouse move) */}
      <div
        ref={auraRef}
        className="leaf-cursor-aura fixed top-0 left-0 -ml-4 -mt-4 h-8 w-8 rounded-full opacity-0 transition-opacity duration-150 will-change-transform"
      />

      {/* Pooled Click Ripple Rings */}
      <div ref={rippleARef} className="leaf-cursor-ripple fixed h-9 w-9 -ml-[18px] -mt-[18px] rounded-full opacity-0" />
      <div ref={rippleBRef} className="leaf-cursor-ripple fixed h-9 w-9 -ml-[18px] -mt-[18px] rounded-full opacity-0" />

      {/* Minimal Leaf Pointer SVG (Exact top-left vertex at 2,2) */}
      <div
        ref={pointerRef}
        className="leaf-cursor-ptr fixed top-0 left-0 -ml-[2px] -mt-[2px] opacity-0 transition-opacity duration-150 will-change-transform"
      >
        <svg
          width="28"
          height="32"
          viewBox="0 0 28 32"
          className="leaf-cursor-svg block overflow-visible"
        >
          <defs>
            <linearGradient id="leafPtrStroke" x1="10%" y1="5%" x2="88%" y2="95%">
              <stop offset="0%" stopColor="#D9FC79" />
              <stop offset="55%" stopColor="#84E27A" />
              <stop offset="100%" stopColor="#2E9D6A" />
            </linearGradient>
            <linearGradient id="leafPtrFill" x1="15%" y1="10%" x2="85%" y2="90%">
              <stop offset="0%" stopColor="#CCF66B" stopOpacity="0.34" />
              <stop offset="60%" stopColor="#228B5D" stopOpacity="0.48" />
              <stop offset="100%" stopColor="#0E3F2B" stopOpacity="0.62" />
            </linearGradient>
          </defs>
          {/* Faceted Leaf Arrowhead Body */}
          <path
            d="M2.2 2.2 L24.5 14.2 L13.8 17.5 L9.8 28.4 Z"
            fill="url(#leafPtrFill)"
            stroke="url(#leafPtrStroke)"
            strokeWidth="2"
            strokeLinejoin="round"
          />
          {/* Central Midrib & Angled Leaf Veins */}
          <path
            d="M4.2 4.5 L13.8 17.5 M7.8 9.4 L14.5 9.1 M10.2 12.6 L17.6 12.4 M7.8 11.0 L7.6 18.0"
            fill="none"
            stroke="#CCF66B"
            strokeWidth="1.25"
            strokeLinecap="round"
          />
        </svg>
      </div>
    </div>,
    document.body,
  );
}
