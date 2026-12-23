import { describe, expect, it } from "vitest";

import { formatCompact, formatImpact, formatNumber, formatPercent } from "./format";

describe("formatNumber", () => {
  it("keeps small values at three significant decimals", () => {
    expect(formatNumber(0.12345)).toBe("0.123");
    expect(formatNumber(1.2345)).toBe("1.235");
  });

  it("groups thousands and drops decimals above 1000", () => {
    expect(formatNumber(1234.567)).toBe("1,234.6");
    expect(formatNumber(1234567)).toBe("1,234,567");
  });

  it("handles zero, negatives and non-finite input", () => {
    expect(formatNumber(0)).toBe("0");
    expect(formatNumber(-42.4242)).toBe("-42.424");
    expect(formatNumber(Number.NaN)).toBe("0");
    expect(formatNumber(Number.POSITIVE_INFINITY)).toBe("0");
    expect(formatNumber("12.5")).toBe("12.5");
  });
});

describe("formatCompact", () => {
  it("abbreviates large magnitudes", () => {
    expect(formatCompact(1234)).toBe("1.2k");
    expect(formatCompact(2_500_000)).toBe("2.50M");
    expect(formatCompact(-7_500_000_000)).toBe("-7.50B");
  });

  it("leaves values below a thousand unchanged", () => {
    expect(formatCompact(999)).toBe("999");
    expect(formatCompact(0.5)).toBe("0.5");
  });

  it("handles non-finite input", () => {
    expect(formatCompact(Number.NaN)).toBe("0");
  });
});

describe("formatImpact", () => {
  it("appends the impact unit", () => {
    expect(formatImpact(12.3456, "kg CO2e")).toBe("12.346 kg CO2e");
  });

  it("omits the unit when there is none", () => {
    expect(formatImpact(12.3456, "")).toBe("12.346");
    expect(formatImpact(12.3456, undefined)).toBe("12.346");
  });
});

describe("formatPercent", () => {
  it("clamps and rounds a share", () => {
    expect(formatPercent(12.345)).toBe("12.3%");
    expect(formatPercent(0.0)).toBe("0.0%");
  });

  it("treats a missing share as zero", () => {
    expect(formatPercent(undefined)).toBe("0.0%");
    expect(formatPercent("")).toBe("0.0%");
  });
});
