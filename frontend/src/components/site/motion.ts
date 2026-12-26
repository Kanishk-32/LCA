export const CANOPY_EASE: [number, number, number, number] = [0.22, 1, 0.36, 1];
export const SNAP_EASE: [number, number, number, number] = [0.2, 0, 0, 1];

export const MOTION_DURATIONS = {
  instant: 0.12,
  fast: 0.16,
  standard: 0.24,
  expressive: 0.42,
  story: 0.72,
} as const;

export const REVEAL_STAGGER = 0.04;

export function revealProps(reduced: boolean | null, delay = 0, yOffset = 14) {
  if (reduced) return {};
  return {
    initial: { opacity: 0, y: yOffset },
    whileInView: { opacity: 1, y: 0 },
    viewport: { once: true, amount: 0.16 },
    transition: { duration: MOTION_DURATIONS.expressive, delay, ease: CANOPY_EASE },
  };
}
