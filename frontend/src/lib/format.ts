/**
 * Number formatting shared by the inspectors and the results panel.
 *
 * The same compact notation used to appear in three components with slightly
 * different thresholds; keeping it here means a result reads the same wherever
 * it is shown, and it can be unit tested directly.
 */

function toFiniteNumber(value: unknown): number {
  const num = typeof value === "number" ? value : Number(value);
  return Number.isFinite(num) ? num : 0;
}

/** Plain number: three decimals below 1000, grouped thousands above. */
export function formatNumber(value: unknown): string {
  const num = toFiniteNumber(value);
  if (num === 0) return "0";
  return Math.abs(num) >= 1000
    ? num.toLocaleString(undefined, { maximumFractionDigits: 1 })
    : num.toLocaleString(undefined, { maximumFractionDigits: 3 });
}

/** Compact magnitude for axis labels and tight cards: 1.2k, 2.50M, -7.50B. */
export function formatCompact(value: unknown): string {
  const num = toFiniteNumber(value);
  const abs = Math.abs(num);
  if (abs >= 1e9) return `${(num / 1e9).toFixed(2)}B`;
  if (abs >= 1e6) return `${(num / 1e6).toFixed(2)}M`;
  if (abs >= 1e3) return `${(num / 1e3).toFixed(1)}k`;
  return formatNumber(num);
}

/** An impact value with its unit, e.g. `12.346 kg CO2e`. */
export function formatImpact(value: unknown, unit?: string | null): string {
  const text = formatNumber(value);
  return unit ? `${text} ${unit}` : text;
}

/** A share as a percentage with one decimal; a missing share reads as 0.0%. */
export function formatPercent(value: unknown): string {
  return `${toFiniteNumber(value).toFixed(1)}%`;
}
