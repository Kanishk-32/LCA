export const CANOPY_EASE: [number, number, number, number] = [0.22, 1, 0.36, 1];

export const MOTION_DURATIONS = {
  instant: 0.12,
  fast: 0.18,
  standard: 0.28,
  expressive: 0.48,
  story: 0.76,
} as const;

export function revealProps(reduced: boolean | null, delay = 0, yOffset = 14) {
  if (reduced) return {};
  return {
    initial: { opacity: 0, y: yOffset },
    whileInView: { opacity: 1, y: 0 },
    viewport: { once: true, amount: 0.16 },
    transition: { duration: MOTION_DURATIONS.expressive, delay, ease: CANOPY_EASE },
  };
}
