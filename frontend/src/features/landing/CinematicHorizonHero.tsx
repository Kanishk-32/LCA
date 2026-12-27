import { useReducedMotion } from "motion/react";
import { useEffect, useRef, useState } from "react";

export function EcoLensEmblem({
  className = "h-12 w-12",
  variant = "hero",
}: {
  className?: string;
  variant?: "hero" | "dark";
}) {
  const isHero = variant === "hero";
  return (
    <svg viewBox="0 0 120 120" className={className} aria-hidden="true">
      <defs>
        <linearGradient id={`emblemLeaf-${variant}`} x1="15%" y1="15%" x2="88%" y2="85%">
          <stop offset="0%" stopColor={isHero ? "#F0FDE0" : "#1B4D36"} />
          <stop offset="48%" stopColor={isHero ? "#CCF66B" : "#246B48"} />
          <stop offset="100%" stopColor={isHero ? "#4ADE80" : "#15803D"} />
        </linearGradient>
        <linearGradient id={`emblemOrbit-${variant}`} x1="0%" y1="20%" x2="100%" y2="80%">
          <stop offset="0%" stopColor={isHero ? "#B7E47B" : "#1E7550"} stopOpacity="0.14" />
          <stop offset="48%" stopColor={isHero ? "#F7FEE7" : "#4ADE80"} stopOpacity="0.96" />
          <stop offset="100%" stopColor={isHero ? "#4ADE80" : "#1E7550"} stopOpacity="0.18" />
        </linearGradient>
      </defs>
      <ellipse
        cx="60"
        cy="63"
        rx="48"
        ry="14.5"
        transform="rotate(-19 60 63)"
        fill="none"
        stroke={`url(#emblemOrbit-${variant})`}
        strokeWidth="3.2"
        strokeLinecap="round"
      />
      <path
        d="M84 28 C 52 29, 34 49, 41 84 C 73 84, 89 63, 84 28 Z"
        fill="none"
        stroke={`url(#emblemLeaf-${variant})`}
        strokeWidth="6.4"
        strokeLinejoin="round"
      />
      <path
        d="M41 89 C 55 74, 67 58, 82 36"
        fill="none"
        stroke={isHero ? "#F7FEE7" : "#166534"}
        strokeWidth="3.8"
        strokeLinecap="round"
      />
      <path
        d="M55 71 L 53 57 M 65 59 L 64 46 M 62 65 L 74 65"
        fill="none"
        stroke={isHero ? "#CCF66B" : "#16A34A"}
        strokeWidth="2.9"
        strokeLinecap="round"
      />
      <circle cx="98" cy="43" r="3.8" fill={isHero ? "#F7FEE7" : "#15803D"} />
    </svg>
  );
}

interface AtmosphericMote {
  x: number;
  y: number;
  r: number;
  phase: number;
  speed: number;
  vx: number;
  vy: number;
  isSpark: boolean;
}

function detectDeviceBudget() {
  if (typeof window === "undefined") return { saveData: false, mobile: false };
  const nav = navigator as Navigator & {
    connection?: { saveData?: boolean; effectiveType?: string };
  };
  const conn = nav.connection;
  const saveData = Boolean(conn?.saveData) || /(^|-)2g$/.test(conn?.effectiveType || "");
  const mobile =
    Boolean(window.matchMedia?.("(pointer: coarse)")?.matches) || window.innerWidth < 768;
  return { saveData, mobile };
}

/**
 * Lightweight dual-theme atmospheric horizon backdrop.
 * Uses responsive static photography plates with a single DPR-capped (<= 1.5)
 * 2D canvas for soft horizon light rays, starlight glints, and drifting motes.
 * Zero WebGL context compilation, zero getImageData pixel loops, single RAF loop
 * that pauses cleanly when off-screen, hidden, or under prefers-reduced-motion.
 */
export function CinematicHorizonEarth() {
  const fxCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const reduced = Boolean(useReducedMotion());

  const [isNight, setIsNight] = useState(
    () =>
      typeof document !== "undefined" &&
      document.documentElement.getAttribute("data-theme") !== "light",
  );
  const nightMixRef = useRef(isNight ? 1 : 0);
  const targetNightRef = useRef(isNight ? 1 : 0);

  // Sync smoothly with html[data-theme] changes
  useEffect(() => {
    const syncTheme = () => {
      const darkActive = document.documentElement.getAttribute("data-theme") !== "light";
      setIsNight(darkActive);
      targetNightRef.current = darkActive ? 1 : 0;
    };
    syncTheme();
    const obs = new MutationObserver(syncTheme);
    obs.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    return () => obs.disconnect();
  }, []);

  // Single lightweight 2D atmospheric canvas (capped DPR <= 1.5, pauses offscreen/hidden, static on reduced motion)
  useEffect(() => {
    const canvas = fxCanvasRef.current;
    if (!canvas) return;
    const { saveData, mobile } = detectDeviceBudget();
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let cancelled = false;
    let rafId = 0;
    let isVisible = true;
    let lastDraw = 0;
    let lastW = 0;
    let lastH = 0;

    // Pre-bake 2 tiny 32x32 soft bokeh sprites once (zero per-frame gradient allocation)
    const makeGlowSprite = (rgb: string) => {
      const sc = document.createElement("canvas");
      sc.width = 32;
      sc.height = 32;
      const sctx = sc.getContext("2d");
      if (sctx) {
        const g = sctx.createRadialGradient(16, 16, 0, 16, 16, 16);
        g.addColorStop(0, `rgba(${rgb}, 0.85)`);
        g.addColorStop(0.5, `rgba(${rgb}, 0.25)`);
        g.addColorStop(1, `rgba(${rgb}, 0)`);
        sctx.fillStyle = g;
        sctx.fillRect(0, 0, 32, 32);
      }
      return sc;
    };
    const spriteDay = makeGlowSprite("253, 234, 156");
    const spriteNight = makeGlowSprite("192, 226, 255");

    const sparkCount = saveData ? 0 : mobile ? 10 : 20;
    const moteCount = saveData ? 0 : mobile ? 8 : 16;
    const particles: AtmosphericMote[] = [
      ...Array.from({ length: sparkCount }, (_, i) => ({
        x: 0.18 + ((i * 0.031 + (i % 3) * 0.015) % 0.64),
        y: 0.72 + ((i * 0.041) % 0.22),
        r: 0.9 + (i % 3) * 0.45,
        phase: i * 1.15,
        speed: 1.45 + (i % 4) * 0.35,
        vx: 0,
        vy: 0,
        isSpark: true,
      })),
      ...Array.from({ length: moteCount }, (_, i) => ({
        x: ((i * 0.145) % 0.92) + 0.04,
        y: ((i * 0.175) % 0.80) + 0.06,
        r: i < 6 ? 2.5 + (i % 3) * 0.8 : 1.0 + (i % 3) * 0.45,
        phase: i * 0.9,
        speed: 0.75 + (i % 3) * 0.3,
        vx: 0.00018 + (i % 4) * 0.00005,
        vy: -0.00011 - (i % 3) * 0.00004,
        isSpark: false,
      })),
    ];

    const resizeCanvas = () => {
      const w = Math.max(320, canvas.clientWidth || 1280);
      const h = Math.max(320, canvas.clientHeight || 720);
      if (w === lastW && h === lastH) return { w, h };
      lastW = w;
      lastH = h;
      const dpr = Math.min(1.5, window.devicePixelRatio || 1);
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      return { w, h };
    };

    const drawFrame = (now: number, advanceMotion: boolean) => {
      const { w, h } = resizeCanvas();
      ctx.clearRect(0, 0, w, h);

      // Smoothly ease theme transition
      if (reduced) {
        nightMixRef.current = targetNightRef.current;
      } else {
        const diff = targetNightRef.current - nightMixRef.current;
        nightMixRef.current =
          Math.abs(diff) < 0.004 ? targetNightRef.current : nightMixRef.current + diff * 0.08;
      }
      const nm = nightMixRef.current;
      const t = now * 0.001;

      // Soft horizon atmospheric glow band (single lightweight radial pass)
      const cx = w * 0.5;
      const cy = h * (0.68 + nm * 0.03);
      const glowRadius = Math.max(w, h) * 0.42;
      const glow = ctx.createRadialGradient(cx, cy, glowRadius * 0.04, cx, cy, glowRadius);
      if (nm > 0.5) {
        const a = 0.14 * nm;
        glow.addColorStop(0, `rgba(183, 228, 123, ${a.toFixed(3)})`);
        glow.addColorStop(0.45, `rgba(96, 165, 250, ${(a * 0.45).toFixed(3)})`);
        glow.addColorStop(1, "rgba(8, 11, 9, 0)");
      } else {
        const a = 0.18 * (1 - nm);
        glow.addColorStop(0, `rgba(255, 244, 196, ${a.toFixed(3)})`);
        glow.addColorStop(0.5, `rgba(204, 246, 107, ${(a * 0.35).toFixed(3)})`);
        glow.addColorStop(1, "rgba(255, 244, 196, 0)");
      }
      ctx.fillStyle = glow;
      ctx.fillRect(0, 0, w, h);

      if (particles.length === 0) return;

      const mr = Math.round(253 + (192 - 253) * nm);
      const mg = Math.round(234 + (226 - 234) * nm);
      const mb = Math.round(156 + (255 - 156) * nm);

      ctx.save();
      ctx.globalCompositeOperation = "lighter";
      for (let i = 0; i < particles.length; i++) {
        const pt = particles[i];
        if (advanceMotion && !pt.isSpark) {
          pt.x = (pt.x + pt.vx) % 1.02;
          pt.y = (pt.y + pt.vy + 1.02) % 1.02;
        }
        const px = pt.x * w;
        const py = pt.y * h + (pt.isSpark || !advanceMotion ? 0 : Math.sin(t * 0.85 + pt.phase) * 6);

        if (pt.isSpark) {
          const twinkle = advanceMotion
            ? 0.28 + 0.72 * Math.pow(0.5 + 0.5 * Math.sin(t * pt.speed + pt.phase), 2.2)
            : 0.55;
          ctx.globalAlpha = (0.42 + 0.16 * nm) * twinkle;
          ctx.fillStyle = nm > 0.5 ? "rgb(204, 246, 107)" : "rgb(255, 224, 148)";
          ctx.beginPath();
          ctx.arc(px, py, pt.r, 0, Math.PI * 2);
          ctx.fill();
        } else {
          const inText = pt.y > 0.12 && pt.y < 0.58 && Math.abs(pt.x - 0.5) < 0.28;
          const shimmer = advanceMotion ? 0.5 + 0.5 * Math.sin(t * pt.speed + pt.phase) : 0.7;
          const alpha = (inText ? 0.12 : 0.48) * shimmer;
          if (pt.r > 2.2) {
            const d = pt.r * 4.4;
            ctx.globalAlpha = alpha * 0.8;
            ctx.drawImage(nm > 0.5 ? spriteNight : spriteDay, px - d / 2, py - d / 2, d, d);
          } else {
            ctx.globalAlpha = alpha;
            ctx.fillStyle = `rgb(${mr}, ${mg}, ${mb})`;
            ctx.beginPath();
            ctx.arc(px, py, pt.r, 0, Math.PI * 2);
            ctx.fill();
          }
        }
      }
      ctx.restore();
    };

    // Draw immediately once for crisp first paint (and static reduced-motion fallback)
    drawFrame(performance.now(), false);

    if (reduced || saveData) {
      const onThemeOrResize = () => {
        if (!cancelled) drawFrame(performance.now(), false);
      };
      const obs = new MutationObserver(onThemeOrResize);
      obs.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
      window.addEventListener("resize", onThemeOrResize, { passive: true });
      return () => {
        cancelled = true;
        obs.disconnect();
        window.removeEventListener("resize", onThemeOrResize);
      };
    }

    // Throttle animation to ~30fps for calm ambiance and minimal battery/GPU draw
    const FRAME_INTERVAL_MS = 33;
    const loop = (now: number) => {
      if (cancelled) return;
      rafId = 0;
      const morphing = Math.abs(targetNightRef.current - nightMixRef.current) >= 0.004;
      if (now - lastDraw >= FRAME_INTERVAL_MS || morphing) {
        lastDraw = now;
        drawFrame(now, true);
      }
      if ((isVisible && !document.hidden) || morphing) {
        rafId = window.requestAnimationFrame(loop);
      }
    };

    const wake = () => {
      if (!cancelled && !rafId && isVisible && !document.hidden) {
        rafId = window.requestAnimationFrame(loop);
      }
    };

    const onVis = () => wake();
    const onResize = () => {
      lastW = 0;
      if (!cancelled) drawFrame(performance.now(), false);
    };
    document.addEventListener("visibilitychange", onVis);
    window.addEventListener("resize", onResize, { passive: true });

    const io =
      typeof IntersectionObserver !== "undefined"
        ? new IntersectionObserver(
            (entries) => {
              const entry = entries[0];
              if (entry) {
                isVisible = entry.isIntersecting;
                wake();
              }
            },
            { threshold: 0.01 },
          )
        : null;
    io?.observe(canvas);

    rafId = window.requestAnimationFrame(loop);
    return () => {
      cancelled = true;
      document.removeEventListener("visibilitychange", onVis);
      window.removeEventListener("resize", onResize);
      io?.disconnect();
      if (rafId) window.cancelAnimationFrame(rafId);
    };
  }, [reduced]);

  return (
    <>
      {/* Responsive crossfading photography plates (Day Sunrise <-> Night Starry Earth) */}
      <div
        aria-hidden="true"
        className="fade-group pointer-events-none absolute inset-0 overflow-hidden bg-[#030710]"
      >
        <img
          src="/assets/hero-aaa-plate.jpg"
          srcSet="/assets/hero-aaa-plate-640.jpg 640w, /assets/hero-aaa-plate.jpg 1600w"
          sizes="100vw"
          width={1600}
          height={900}
          alt=""
          loading={isNight ? "lazy" : "eager"}
          decoding="async"
          className={`absolute inset-0 h-full w-full object-cover object-bottom select-none transition-opacity duration-700 ease-in-out ${
            isNight ? "opacity-0" : "opacity-100 animate-aaa-breathe"
          }`}
        />
        <img
          src="/assets/hero-night-plate.jpg"
          srcSet="/assets/hero-night-plate-640.jpg 640w, /assets/hero-night-plate.jpg 1600w"
          sizes="100vw"
          width={1600}
          height={900}
          alt=""
          loading={isNight ? "eager" : "lazy"}
          decoding="async"
          className={`absolute inset-0 h-full w-full object-cover object-bottom select-none transition-opacity duration-700 ease-in-out ${
            isNight ? "opacity-100 animate-aaa-breathe" : "opacity-0"
          }`}
        />
        {/* Soft vignette for crisp foreground headline legibility */}
        <div
          className="pointer-events-none absolute inset-0"
          style={{
            background:
              "radial-gradient(ellipse 75% 60% at 50% 28%, rgba(8, 11, 9, 0.28) 0%, rgba(8, 11, 9, 0.08) 55%, rgba(4, 10, 7, 0.42) 100%)",
          }}
        />
      </div>

      {/* Single lightweight DPR-capped atmospheric canvas */}
      <canvas
        ref={fxCanvasRef}
        aria-label="Subtle atmospheric horizon light and drifting motes above Earth"
        className="pointer-events-none absolute inset-0 z-[1] h-full w-full"
      />
    </>
  );
}
