import { useReducedMotion } from "motion/react";
import { useEffect, useRef, useState } from "react";

const VS_AAA = `
attribute vec2 a_pos;
varying vec2 v_uv;
void main() {
  v_uv = a_pos * 0.5 + 0.5;
  gl_Position = vec4(a_pos, 0.0, 1.0);
}
`;

// Unified Dual-Theme AAA Game-Menu Cinema Shader:
// - Light Theme (u_nightMix = 0.0): Golden Sunrise Dawn Earth (/assets/hero-aaa-plate.jpg)
// - Dark Theme  (u_nightMix = 1.0): Starry Midnight Night Earth (/assets/hero-night-plate.jpg)
// - Smoothly interpolates horizon curvature, continuous 3D foreshortened planetary revolution,
//   cloud parallax, multi-frequency foliage sway, and theme-matched volumetric rays/corona when switching themes.
const FS_AAA = `
precision highp float;
varying vec2 v_uv;
uniform sampler2D u_plateDay;
uniform sampler2D u_stripDay;
uniform sampler2D u_plateNight;
uniform sampler2D u_stripNight;
uniform float u_time;
uniform float u_aspect;
uniform float u_reduced;
uniform float u_nightMix;

const float ROT_SPAN = 0.58;
const float DIST_MIN = 0.72;
const float DIST_MAX = 1.015;

float leafPocket(vec2 uv, vec2 center, float rad) {
  return exp(-dot(uv - center, uv - center) / (rad * rad));
}

void main() {
  float plateAspect = 16.0 / 9.0;
  vec2 pUv = v_uv;
  if (u_aspect > plateAspect) {
    float sy = plateAspect / max(0.01, u_aspect);
    pUv.y = v_uv.y * sy;
  } else {
    float sx = u_aspect / plateAspect;
    pUv.x = 0.5 + (v_uv.x - 0.5) * sx;
  }

  float motionScale = 1.0 - u_reduced;

  // Subtle breathing zoom shared across both Light (Sunrise) and Dark (Night) themes
  float breath = 1.0 - (0.0035 + 0.0035 * sin(u_time * 0.14)) * motionScale;
  pUv = vec2(0.5 + (pUv.x - 0.5) * breath, pUv.y * breath);

  // Interpolated horizon curvature between Sunrise plate (0.318, R=1.88) and Starry Night plate (0.288, R=1.72)
  float crestY = mix(0.318, 0.288, u_nightMix);
  float R = mix(1.88, 1.72, u_nightMix);
  vec2 p = vec2((pUv.x - 0.5) * plateAspect, pUv.y);
  vec2 d = (p - vec2(0.0, crestY - R)) / R;
  float dist = length(d);
  float ang = atan(d.x, d.y);

  // Corner foliage silhouettes & organic wind gusts
  float dLeft = length(vec2(pUv.x / 0.23, pUv.y / 0.32));
  float bushLeftGeom = 1.0 - smoothstep(0.45, 0.98, dLeft);

  float dRight = length(vec2((1.0 - pUv.x) / 0.24, pUv.y / 0.32));
  float bushRightGeom = 1.0 - smoothstep(0.45, 0.98, dRight);

  float dTopLeft = length(vec2(pUv.x / 0.14, (1.0 - pUv.y) / 0.22));
  float bushTopLeft = 1.0 - smoothstep(0.48, 0.98, dTopLeft);

  float gust = 0.65 + 0.35 * sin(u_time * 0.42);
  float tipLeft = smoothstep(0.10, 0.88, dLeft) * bushLeftGeom;
  float tipRight = smoothstep(0.10, 0.88, dRight) * bushRightGeom;
  float tipTopLeft = smoothstep(0.10, 0.90, dTopLeft) * bushTopLeft;

  vec2 sway = vec2(0.0);
  sway += tipLeft * gust * vec2(
    sin(u_time * 1.05 + pUv.y * 8.5) * 0.0088 + sin(u_time * 1.85 + pUv.x * 11.0) * 0.0032,
    cos(u_time * 0.88 + pUv.x * 7.5) * 0.0048
  );
  sway += tipRight * gust * vec2(
    sin(u_time * 0.96 + pUv.y * 8.0 + 1.4) * 0.0088 + sin(u_time * 1.72 + pUv.x * 10.5) * 0.0032,
    cos(u_time * 0.82 + pUv.x * 8.0 + 0.9) * 0.0048
  );
  sway += tipTopLeft * gust * vec2(
    sin(u_time * 1.12 + pUv.y * 9.5 + 2.1) * 0.0072,
    cos(u_time * 0.92 + pUv.x * 9.5 + 0.5) * 0.0042
  );

  // Aerial drifting leaf pockets covering both Light and Night leaf locations
  float floatDay =
    leafPocket(pUv, vec2(0.058, 0.725), 0.064) +
    leafPocket(pUv, vec2(0.172, 0.505), 0.038) +
    leafPocket(pUv, vec2(0.105, 0.435), 0.038) +
    leafPocket(pUv, vec2(0.145, 0.355), 0.036) +
    leafPocket(pUv, vec2(0.872, 0.472), 0.038) +
    leafPocket(pUv, vec2(0.840, 0.382), 0.038) +
    leafPocket(pUv, vec2(0.985, 0.640), 0.046);

  float floatNight =
    leafPocket(pUv, vec2(0.070, 0.770), 0.060) +
    leafPocket(pUv, vec2(0.168, 0.440), 0.036) +
    leafPocket(pUv, vec2(0.145, 0.310), 0.034) +
    leafPocket(pUv, vec2(0.815, 0.355), 0.036) +
    leafPocket(pUv, vec2(0.945, 0.570), 0.045);

  float floatWeights = min(1.0, mix(floatDay, floatNight, u_nightMix));
  sway += floatWeights * vec2(
    sin(u_time * 1.15 + pUv.x * 16.0) * 0.0062 + sin(u_time * 1.9) * 0.0020,
    cos(u_time * 0.95 + pUv.y * 15.0) * 0.0066
  );

  // Subtle low cloud drift along left & right horizon skies
  float skyWing = smoothstep(0.30, 0.40, pUv.y) * (1.0 - smoothstep(0.48, 0.68, pUv.y)) *
                  (1.0 - smoothstep(0.22, 0.44, 0.5 - abs(pUv.x - 0.5)));
  vec2 cloudDrift = vec2(sin(u_time * 0.28 + pUv.y * 4.2) * 0.0075 * skyWing, 0.0);

  vec2 fgUv = clamp(pUv - (sway + cloudDrift) * motionScale, vec2(0.002), vec2(0.998));
  vec3 dayStatic = texture2D(u_plateDay, fgUv).rgb;
  vec3 nightStatic = texture2D(u_plateNight, fgUv).rgb;
  vec3 plateStaticAndSway = mix(dayStatic, nightStatic, u_nightMix);

  // Luminance-assisted bush silhouette mask so rotating ocean peeks cleanly between outer swaying leaves
  float fgLum = dot(plateStaticAndSway, vec3(0.299, 0.587, 0.114));
  float outerLeftWeight = (1.0 - smoothstep(0.48, 0.92, dLeft)) * (0.45 + 0.55 * (1.0 - smoothstep(0.18, 0.42, fgLum)));
  float outerRightWeight = (1.0 - smoothstep(0.48, 0.92, dRight)) * (0.45 + 0.55 * (1.0 - smoothstep(0.18, 0.42, fgLum)));
  float bushMask = clamp(max(max(outerLeftWeight, outerRightWeight), bushTopLeft), 0.0, 1.0);

  // Continuous 3D-foreshortened Earth revolution + upper cloud parallax shared smoothly across themes
  float globeInside = (1.0 - smoothstep(0.935, 0.988, dist)) * step(DIST_MIN + 0.01, dist) * step(0.0, pUv.y);
  float globeMask = clamp(globeInside * (1.0 - bushMask), 0.0, 1.0);

  float depthScale = mix(1.10, 0.74, smoothstep(0.83, 0.98, dist));
  float rotAng = u_time * 0.0068 * motionScale * depthScale;
  float angNormalized = ang / ROT_SPAN;
  float uStrip = fract((angNormalized + 0.5) - rotAng);
  float vStrip = clamp((dist - DIST_MIN) / (DIST_MAX - DIST_MIN), 0.004, 0.996);

  vec3 dayEarth = texture2D(u_stripDay, vec2(uStrip, vStrip)).rgb;
  vec3 nightEarth = texture2D(u_stripNight, vec2(uStrip, vStrip)).rgb;

  // Parallax cloud sheen layer ahead of surface land
  float cloudAng = u_time * 0.0094 * motionScale * depthScale;
  float uCloud = fract((angNormalized + 0.5) - cloudAng);
  vec3 dayCloud = texture2D(u_stripDay, vec2(uCloud, vStrip)).rgb;
  vec3 nightCloud = texture2D(u_stripNight, vec2(uCloud, vStrip)).rgb;
  dayEarth = mix(dayEarth, dayCloud * 1.08, smoothstep(0.42, 0.72, dot(dayCloud, vec3(0.3, 0.58, 0.12))) * 0.34);
  nightEarth = mix(nightEarth, nightCloud * 1.06, smoothstep(0.38, 0.70, dot(nightCloud, vec3(0.25, 0.45, 0.30))) * 0.30);

  vec3 rotatingEarth = mix(dayEarth, nightEarth, u_nightMix);
  vec3 col = mix(plateStaticAndSway, rotatingEarth, globeMask);

  // Volumetric Rays, Corona, Anamorphic Streak & Rim Scatter adapted seamlessly from Day Gold -> Night Ice/Starlight
  vec2 toSun = vec2((pUv.x - 0.5) * plateAspect, pUv.y - crestY);
  float sunDist = length(vec2(toSun.x * 0.56, toSun.y * 1.12));
  float pulse = 0.5 + 0.5 * sin(u_time * 1.05);
  float pulseSlow = 0.5 + 0.5 * sin(u_time * 0.48 + 1.2);
  float rayAngle = atan(max(0.01, toSun.y + 0.04), toSun.x);

  float broadRays = 0.5 + 0.5 * sin(rayAngle * 9.0 - u_time * 0.34);
  float fineRays = 0.5 + 0.5 * sin(rayAngle * 22.0 + u_time * 0.48);
  float rayEnv = smoothstep(-0.04, 0.34, toSun.y) * smoothstep(0.50, 0.08, toSun.y) * exp(-sunDist * 1.45);
  float rayStrength = mix(0.14 + pulse * 0.08, 0.09 + pulse * 0.05, u_nightMix);
  float liveRays = (broadRays * 0.62 + fineRays * 0.38) * rayEnv * rayStrength;

  float solarCore = exp(-sunDist * 7.2) * (0.20 + pulse * 0.14);
  float outerCorona = exp(-sunDist * 2.8) * (0.09 + pulseSlow * 0.06);
  float anamorphicStreak = exp(-abs(toSun.y) * 52.0) * exp(-abs(toSun.x) * 2.4) * (0.15 + pulse * 0.09);

  float rimBand = smoothstep(0.92, 0.965, dist) * (1.0 - smoothstep(0.975, 1.005, dist));
  float rimWave = rimBand * (0.5 + 0.5 * sin(ang * 10.0 - u_time * 0.9)) * exp(-abs(pUv.x - 0.5) * 2.2) * 0.18;
  float earthGlint = globeMask * exp(-abs(pUv.x - 0.5) * 3.4) * smoothstep(0.84, 0.96, dist) * (0.15 + 0.07 * sin(u_time * 0.85));

  vec3 beamHue = mix(vec3(1.0, 0.93, 0.58), vec3(0.45, 0.78, 1.0), u_nightMix);
  vec3 coreHue = mix(vec3(1.0, 0.98, 0.84), vec3(0.96, 0.95, 1.0), u_nightMix);

  col += (beamHue * (liveRays + outerCorona + rimWave + earthGlint) + coreHue * (solarCore + anamorphicStreak)) * motionScale;

  gl_FragColor = vec4(col, 1.0);
}
`;

function compileShader(gl: WebGLRenderingContext, type: number, src: string): WebGLShader | null {
  const s = gl.createShader(type);
  if (!s) return null;
  gl.shaderSource(s, src);
  gl.compileShader(s);
  if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) {
    gl.deleteShader(s);
    return null;
  }
  return s;
}

function buildSeamlessEarthStrip(
  img: HTMLImageElement,
  crestY: number,
  R: number,
): HTMLCanvasElement {
  const W = img.width || 1920;
  const H = img.height || 1080;
  const plateAspect = 16.0 / 9.0;
  const srcCanvas = document.createElement("canvas");
  srcCanvas.width = W;
  srcCanvas.height = H;
  const sctx = srcCanvas.getContext("2d");
  const outCanvas = document.createElement("canvas");
  outCanvas.width = 512;
  outCanvas.height = 256;
  const octx = outCanvas.getContext("2d");
  if (!sctx || !octx) return outCanvas;

  sctx.drawImage(img, 0, 0, W, H);
  const srcData = sctx.getImageData(0, 0, W, H).data;
  const outImg = octx.createImageData(512, 256);
  const dst = outImg.data;

  const ROT_SPAN = 0.58;
  const DIST_MIN = 0.72;
  const DIST_MAX = 1.015;

  const sampleBilinear = (u: number, v: number): [number, number, number] => {
    const px = Math.max(0, Math.min(W - 1.001, u * (W - 1)));
    const py = Math.max(0, Math.min(H - 1.001, (1.0 - v) * (H - 1)));
    const x0 = Math.floor(px);
    const y0 = Math.floor(py);
    const fx = px - x0;
    const fy = py - y0;
    const i00 = (y0 * W + x0) * 4;
    const i10 = (y0 * W + x0 + 1) * 4;
    const i01 = ((y0 + 1) * W + x0) * 4;
    const i11 = ((y0 + 1) * W + x0 + 1) * 4;
    const w00 = (1 - fx) * (1 - fy);
    const w10 = fx * (1 - fy);
    const w01 = (1 - fx) * fy;
    const w11 = fx * fy;
    return [
      srcData[i00] * w00 + srcData[i10] * w10 + srcData[i01] * w01 + srcData[i11] * w11,
      srcData[i00 + 1] * w00 + srcData[i10 + 1] * w10 + srcData[i01 + 1] * w01 + srcData[i11 + 1] * w11,
      srcData[i00 + 2] * w00 + srcData[i10 + 2] * w10 + srcData[i01 + 2] * w01 + srcData[i11 + 2] * w11,
    ];
  };

  for (let y = 0; y < 256; y++) {
    const vStrip = 1.0 - y / 255;
    const dist = DIST_MIN + vStrip * (DIST_MAX - DIST_MIN);
    const tLat = Math.max(0, Math.min(1, (dist - 0.80) / 0.18));
    const safeMaxAng = 0.195 + tLat * 0.085;

    for (let x = 0; x < 512; x++) {
      const uStrip = x / 512;
      const ang = (uStrip - 0.5) * ROT_SPAN;

      const sampleCleanEarth = (a: number): [number, number, number] => {
        let cleanA = a;
        if (Math.abs(cleanA) > safeMaxAng) {
          const excess = Math.abs(cleanA) - safeMaxAng;
          cleanA = Math.sign(cleanA) * (safeMaxAng - Math.min(0.14, excess));
        }
        const dx = dist * Math.sin(cleanA);
        const dy = dist * Math.cos(cleanA);
        const u = 0.5 + (dx * R) / plateAspect;
        const v = crestY - R + dy * R;
        return sampleBilinear(u, v);
      };

      let [r, g, b] = sampleCleanEarth(ang);

      const edgeDist = Math.min(uStrip, 1.0 - uStrip);
      const seamHalf = 0.10;
      if (edgeDist < seamHalf) {
        const s = edgeDist / seamHalf;
        const smooth = s * s * (3 - 2 * s);
        const mixWeight = 0.5 * (1 - smooth);
        const oppAng = ang > 0 ? ang - ROT_SPAN : ang + ROT_SPAN;
        const [ro, go, bo] = sampleCleanEarth(oppAng);
        r = r * (1 - mixWeight) + ro * mixWeight;
        g = g * (1 - mixWeight) + go * mixWeight;
        b = b * (1 - mixWeight) + bo * mixWeight;
      }

      const idx = (y * 512 + x) * 4;
      dst[idx] = Math.round(r);
      dst[idx + 1] = Math.round(g);
      dst[idx + 2] = Math.round(b);
      dst[idx + 3] = 255;
    }
  }
  octx.putImageData(outImg, 0, 0);
  return outCanvas;
}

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

interface DustParticle {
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

export function CinematicHorizonEarth() {
  const glCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const fxCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const reduced = Boolean(useReducedMotion());

  const [isNight, setIsNight] = useState(
    () => typeof document !== "undefined" && document.documentElement.getAttribute("data-theme") !== "light",
  );
  const nightMixRef = useRef(isNight ? 1.0 : 0.0);
  const targetNightRef = useRef(isNight ? 1.0 : 0.0);
  const isHeroVisibleRef = useRef(true);
  const wakeCallbacksRef = useRef<Set<() => void>>(new Set());

  // Pause hero WebGL & particle RAF loops completely whenever scrolled off-screen or backgrounded
  useEffect(() => {
    const el = glCanvasRef.current;
    if (!el) return;

    const notify = () => {
      if (isHeroVisibleRef.current && !document.hidden) {
        wakeCallbacksRef.current.forEach((fn) => fn());
      }
    };

    const onVis = () => notify();
    document.addEventListener("visibilitychange", onVis);

    const io =
      typeof IntersectionObserver !== "undefined"
        ? new IntersectionObserver(
            (entries) => {
              const entry = entries[0];
              if (entry) {
                isHeroVisibleRef.current = entry.isIntersecting;
                notify();
              }
            },
            { threshold: 0.01 },
          )
        : null;
    io?.observe(el);

    return () => {
      document.removeEventListener("visibilitychange", onVis);
      io?.disconnect();
    };
  }, []);

  // Watch html[data-theme] cleanly so Light <-> Dark triggers silky shader crossfade & CSS transition
  useEffect(() => {
    const syncTheme = () => {
      const darkActive = document.documentElement.getAttribute("data-theme") !== "light";
      setIsNight(darkActive);
      targetNightRef.current = darkActive ? 1.0 : 0.0;
    };
    syncTheme();
    const obs = new MutationObserver(syncTheme);
    obs.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    return () => obs.disconnect();
  }, []);

  // 1. Live GPU WebGL Dual-Theme Shader (Smooth transition Day Sunrise <-> Night Starry Earth)
  useEffect(() => {
    const canvas = glCanvasRef.current;
    if (!canvas) return;
    const { saveData, mobile } = detectDeviceBudget();
    // Save-Data: keep the static dual-theme plates and skip the GPU shader entirely.
    if (saveData) {
      canvas.style.opacity = "0";
      return;
    }
    let cancelled = false;
    let rafId = 0;

    const loadImg = (src: string) =>
      new Promise<HTMLImageElement>((resolve, reject) => {
        const im = new Image();
        im.onload = () => resolve(im);
        im.onerror = reject;
        im.src = src;
      });

    Promise.all([loadImg("/assets/hero-aaa-plate.jpg"), loadImg("/assets/hero-night-plate.jpg")])
      .then(([dayImg, nightImg]) => {
        if (cancelled) return;

        const gl =
          canvas.getContext("webgl", { alpha: false, antialias: true }) ||
          canvas.getContext("experimental-webgl", { alpha: false, antialias: true });

        if (gl && gl instanceof WebGLRenderingContext) {
          const vs = compileShader(gl, gl.VERTEX_SHADER, VS_AAA);
          const fs = compileShader(gl, gl.FRAGMENT_SHADER, FS_AAA);
          const prog = vs && fs ? gl.createProgram() : null;
          if (prog && vs && fs) {
            gl.attachShader(prog, vs);
            gl.attachShader(prog, fs);
            gl.linkProgram(prog);
            if (gl.getProgramParameter(prog, gl.LINK_STATUS)) {
              const buf = gl.createBuffer();
              gl.bindBuffer(gl.ARRAY_BUFFER, buf);
              gl.bufferData(
                gl.ARRAY_BUFFER,
                new Float32Array([-1, -1, 1, -1, -1, 1, -1, 1, 1, -1, 1, 1]),
                gl.STATIC_DRAW,
              );

              const locPos = gl.getAttribLocation(prog, "a_pos");
              const locTime = gl.getUniformLocation(prog, "u_time");
              const locAspect = gl.getUniformLocation(prog, "u_aspect");
              const locReduced = gl.getUniformLocation(prog, "u_reduced");
              const locNightMix = gl.getUniformLocation(prog, "u_nightMix");

              const locPlateDay = gl.getUniformLocation(prog, "u_plateDay");
              const locStripDay = gl.getUniformLocation(prog, "u_stripDay");
              const locPlateNight = gl.getUniformLocation(prog, "u_plateNight");
              const locStripNight = gl.getUniformLocation(prog, "u_stripNight");

              const makePotTex = (srcCanvasOrImg: HTMLImageElement | HTMLCanvasElement, wrapS: number) => {
                let source = srcCanvasOrImg;
                if (srcCanvasOrImg instanceof HTMLImageElement) {
                  const pot = document.createElement("canvas");
                  pot.width = mobile ? 1024 : 2048;
                  pot.height = mobile ? 512 : 1024;
                  const pctx = pot.getContext("2d");
                  if (pctx) {
                    pctx.imageSmoothingEnabled = true;
                    pctx.imageSmoothingQuality = "high";
                    pctx.drawImage(srcCanvasOrImg, 0, 0, pot.width, pot.height);
                  }
                  source = pot;
                }
                const tex = gl.createTexture();
                gl.bindTexture(gl.TEXTURE_2D, tex);
                gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, wrapS);
                gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
                gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
                gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
                gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, 1);
                gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, source);
                return tex;
              };

              const texPlateDay = makePotTex(dayImg, gl.CLAMP_TO_EDGE);
              const texStripDay = makePotTex(buildSeamlessEarthStrip(dayImg, 0.318, 1.88), gl.REPEAT);
              const texPlateNight = makePotTex(nightImg, gl.CLAMP_TO_EDGE);
              const texStripNight = makePotTex(buildSeamlessEarthStrip(nightImg, 0.288, 1.72), gl.REPEAT);

              const start = performance.now();
              let lastNow = start;
              let probed = false;

              const drawOnce = (now: number) => {
                if (cancelled) return;
                const dt = Math.min(0.1, (now - lastNow) * 0.001);
                lastNow = now;

                // Smooth exponential theme transition (~1.2s cinematic day-to-night crossfade)
                if (reduced) {
                  nightMixRef.current = targetNightRef.current;
                } else {
                  const diff = targetNightRef.current - nightMixRef.current;
                  nightMixRef.current = Math.abs(diff) < 0.002 ? targetNightRef.current : nightMixRef.current + diff * Math.min(1, dt * 2.1);
                }

                // Cap DPR (1x desktop, 0.75x mobile) — keeps Retina scroll smooth with far less GPU fragment load
                const maxDpr = mobile ? 0.75 : 1.0;
                const dpr = Math.min(maxDpr, window.devicePixelRatio || 1);
                const cw = Math.max(320, canvas.clientWidth || 1280);
                const ch = Math.max(480, canvas.clientHeight || 720);
                const tw = Math.round(cw * dpr);
                const th = Math.round(ch * dpr);
                if (canvas.width !== tw || canvas.height !== th) {
                  canvas.width = tw;
                  canvas.height = th;
                }

                gl.viewport(0, 0, tw, th);
                gl.useProgram(prog);
                gl.bindBuffer(gl.ARRAY_BUFFER, buf);
                gl.enableVertexAttribArray(locPos);
                gl.vertexAttribPointer(locPos, 2, gl.FLOAT, false, 0, 0);

                gl.activeTexture(gl.TEXTURE0);
                gl.bindTexture(gl.TEXTURE_2D, texPlateDay);
                gl.uniform1i(locPlateDay, 0);

                gl.activeTexture(gl.TEXTURE1);
                gl.bindTexture(gl.TEXTURE_2D, texStripDay);
                gl.uniform1i(locStripDay, 1);

                gl.activeTexture(gl.TEXTURE2);
                gl.bindTexture(gl.TEXTURE_2D, texPlateNight);
                gl.uniform1i(locPlateNight, 2);

                gl.activeTexture(gl.TEXTURE3);
                gl.bindTexture(gl.TEXTURE_2D, texStripNight);
                gl.uniform1i(locStripNight, 3);

                gl.uniform1f(locTime, (now - start) * 0.001);
                gl.uniform1f(locAspect, cw / ch);
                gl.uniform1f(locReduced, reduced ? 1.0 : 0.0);
                gl.uniform1f(locNightMix, nightMixRef.current);
                gl.drawArrays(gl.TRIANGLES, 0, 6);

                if (!probed) {
                  probed = true;
                  const px = new Uint8Array(4);
                  gl.readPixels(Math.floor(tw / 2), Math.floor(th * 0.30), 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
                  if (px[0] + px[1] + px[2] === 0 || gl.getError() !== gl.NO_ERROR) {
                    canvas.style.opacity = "0";
                    return;
                  }
                }
              };

              const renderGl = (now: number) => {
                if (cancelled) return;
                rafId = 0;
                drawOnce(now);
                if (canvas.style.opacity === "0") return;
                const stillMorphing = Math.abs(targetNightRef.current - nightMixRef.current) >= 0.002;
                if ((isHeroVisibleRef.current && !document.hidden) || stillMorphing) {
                  rafId = window.requestAnimationFrame(renderGl);
                }
              };

              const wakeGl = () => {
                if (!cancelled && !rafId && canvas.style.opacity !== "0") {
                  lastNow = performance.now();
                  rafId = window.requestAnimationFrame(renderGl);
                }
              };
              wakeCallbacksRef.current.add(wakeGl);

              rafId = window.requestAnimationFrame(renderGl);
              return;
            }
          }
        }
        canvas.style.opacity = "0";
      })
      .catch(() => {
        canvas.style.opacity = "0";
      });

    return () => {
      cancelled = true;
      wakeCallbacksRef.current.clear();
      if (rafId) window.cancelAnimationFrame(rafId);
    };
  }, [reduced]);

  // 2. Smooth 60fps Aerial Dust/Star Motes & City-Light Sparks (pauses when hero is off-screen, caches bokeh sprite)
  useEffect(() => {
    const fxCanvas = fxCanvasRef.current;
    if (!fxCanvas || reduced) return;
    const { saveData, mobile } = detectDeviceBudget();
    if (saveData) return;
    const ctx = fxCanvas.getContext("2d");
    if (!ctx) return;

    let cancelled = false;
    let rafId = 0;

    // Pre-bake 2 tiny 32x32 soft bokeh sprites once to eliminate per-frame gradient allocation
    const makeGlowSprite = (rgb: string) => {
      const sc = document.createElement("canvas");
      sc.width = 32;
      sc.height = 32;
      const sctx = sc.getContext("2d");
      if (sctx) {
        const g = sctx.createRadialGradient(16, 16, 0, 16, 16, 16);
        g.addColorStop(0, `rgba(${rgb}, 0.9)`);
        g.addColorStop(1, `rgba(${rgb}, 0)`);
        sctx.fillStyle = g;
        sctx.fillRect(0, 0, 32, 32);
      }
      return sc;
    };
    const spriteDay = makeGlowSprite("253, 234, 156");
    const spriteNight = makeGlowSprite("192, 226, 255");

    const sparkCount = mobile ? 12 : 24;
    const moteCount = mobile ? 10 : 20;
    const particles: DustParticle[] = [
      ...Array.from({ length: sparkCount }, (_, i) => ({
        x: 0.20 + ((i * 0.029 + (i % 3) * 0.014) % 0.60),
        y: 0.72 + ((i * 0.039) % 0.22),
        r: 0.8 + (i % 3) * 0.45,
        phase: i * 1.1,
        speed: 1.9 + (i % 4) * 0.5,
        vx: 0,
        vy: 0,
        isSpark: true,
      })),
      ...Array.from({ length: moteCount }, (_, i) => ({
        x: ((i * 0.15) % 0.92) + 0.04,
        y: ((i * 0.18) % 0.82) + 0.05,
        r: i < 7 ? 2.4 + (i % 3) * 0.9 : 1.0 + (i % 3) * 0.5,
        phase: i * 0.85,
        speed: 0.9 + (i % 3) * 0.35,
        vx: 0.00014 + (i % 4) * 0.00004,
        vy: -0.00009 - (i % 3) * 0.00003,
        isSpark: false,
      })),
    ];

    const renderFx = (now: number) => {
      if (cancelled) return;
      rafId = 0;
      const w = fxCanvas.clientWidth || 1280;
      const h = fxCanvas.clientHeight || 720;
      if (fxCanvas.width !== w || fxCanvas.height !== h) {
        fxCanvas.width = w;
        fxCanvas.height = h;
      }
      ctx.clearRect(0, 0, w, h);
      const t = now * 0.001;
      const nm = nightMixRef.current;

      const mr = Math.round(253 + (192 - 253) * nm);
      const mg = Math.round(234 + (226 - 234) * nm);
      const mb = Math.round(156 + (255 - 156) * nm);

      ctx.save();
      ctx.globalCompositeOperation = "lighter";
      for (let i = 0; i < particles.length; i++) {
        const pt = particles[i];
        if (!pt.isSpark) {
          pt.x = (pt.x + pt.vx) % 1.02;
          pt.y = (pt.y + pt.vy + 1.02) % 1.02;
        }
        const px = pt.x * w;
        const py = pt.y * h + (pt.isSpark ? 0 : Math.sin(t * 0.95 + pt.phase) * 7);

        if (pt.isSpark) {
          const twinkle = 0.25 + 0.75 * Math.pow(0.5 + 0.5 * Math.sin(t * pt.speed + pt.phase), 2.5);
          ctx.globalAlpha = (0.50 + 0.14 * nm) * twinkle;
          ctx.fillStyle = "rgb(255, 214, 124)";
          ctx.beginPath();
          ctx.arc(px, py, pt.r, 0, Math.PI * 2);
          ctx.fill();
        } else {
          const inText = pt.y > 0.14 && pt.y < 0.60 && Math.abs(pt.x - 0.5) < 0.26;
          const alpha = (inText ? 0.14 : 0.58) * (0.5 + 0.5 * Math.sin(t * pt.speed + pt.phase));
          if (pt.r > 2.2) {
            const d = pt.r * 4.4;
            ctx.globalAlpha = alpha * 0.85;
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

      if (isHeroVisibleRef.current && !document.hidden) {
        rafId = window.requestAnimationFrame(renderFx);
      }
    };

    const wakeFx = () => {
      if (!cancelled && !rafId) {
        rafId = window.requestAnimationFrame(renderFx);
      }
    };
    wakeCallbacksRef.current.add(wakeFx);

    rafId = window.requestAnimationFrame(renderFx);
    return () => {
      cancelled = true;
      wakeCallbacksRef.current.delete(wakeFx);
      if (rafId) window.cancelAnimationFrame(rafId);
    };
  }, [reduced]);

  return (
    <>
      {/* Smooth Crossfading Fallback Plates under WebGL (Day Sunrise <-> Night Starry) */}
      <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden bg-[#030710]">
        <img
          src="/assets/hero-aaa-plate.jpg"
          srcSet="/assets/hero-aaa-plate-640.jpg 640w, /assets/hero-aaa-plate.jpg 1600w"
          sizes="100vw"
          width={1600}
          height={900}
          alt=""
          loading={isNight ? "lazy" : "eager"}
          decoding="async"
          className={`absolute inset-0 h-full w-full object-cover object-bottom select-none transition-opacity duration-1000 ease-in-out ${
            isNight ? "opacity-0" : "opacity-100"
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
          className={`absolute inset-0 h-full w-full object-cover object-bottom select-none transition-opacity duration-1000 ease-in-out ${
            isNight ? "opacity-100" : "opacity-0"
          }`}
        />
      </div>

      {/* Real-Time Dual-Theme GPU Shader Canvas */}
      <canvas
        ref={glCanvasRef}
        aria-label="Slowly revolving Earth horizon and gently swaying forest canopy"
        className="pointer-events-none absolute inset-0 z-[1] h-full w-full transition-opacity duration-300"
      />

      {/* Lightweight 60fps Warm/Starlight Motes & City Glints */}
      <canvas
        ref={fxCanvasRef}
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 z-[2] h-full w-full"
      />
    </>
  );
}
