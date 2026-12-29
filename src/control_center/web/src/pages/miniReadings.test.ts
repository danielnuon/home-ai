/**
 * @file Tests for miniReadings exports: sampleState, percent, gib, fraction, swapText.
 */
import { describe, expect, it } from "vitest";

import { fraction, gib, percent, sampleState, swapText } from "./miniReadings";

describe("sampleState", () => {
  it("returns fresh at exactly 90000ms old", () => {
    const now = Date.now();
    const stamp = new Date(now - 90000).toISOString();
    expect(sampleState(stamp, now)).toBe("fresh");
  });

  it("returns stale at 90001ms old", () => {
    const now = Date.now();
    const stamp = new Date(now - 90001).toISOString();
    expect(sampleState(stamp, now)).toBe("stale");
  });

  it("returns fresh when 5000ms ahead", () => {
    const now = Date.now();
    const stamp = new Date(now + 5000).toISOString();
    expect(sampleState(stamp, now)).toBe("fresh");
  });

  it("returns missing when 5001ms ahead", () => {
    const now = Date.now();
    const stamp = new Date(now + 5001).toISOString();
    expect(sampleState(stamp, now)).toBe("missing");
  });

  it("treats explicit offset equivalent to Z as valid", () => {
    const now = Date.now();
    const stamp = new Date(now - 1000).toISOString().replace("Z", "+00:00");
    expect(sampleState(stamp, now)).toBe("fresh");
  });

  it("treats +01:00 offset as valid", () => {
    const now = Date.now();
    const stamp = new Date(now - 1000).toISOString().replace("Z", "+01:00");
    expect(sampleState(stamp, now)).toBe("fresh");
  });

  it("returns missing for a bad date string", () => {
    expect(sampleState("not-a-date", Date.now())).toBe("missing");
  });

  it("returns missing for a timezone-free date", () => {
    const now = Date.now();
    const stamp = new Date(now - 1000).toISOString().replace("Z", "");
    expect(sampleState(stamp, now)).toBe("missing");
  });

  it("returns missing for a timezone-free date matching current time", () => {
    const now = Date.now();
    const stamp = new Date(now).toISOString().replace("Z", "");
    expect(sampleState(stamp, now)).toBe("missing");
  });

  it("returns missing for null stamp", () => {
    expect(sampleState(null, Date.now())).toBe("missing");
  });

  it("returns missing for undefined stamp", () => {
    expect(sampleState(undefined, Date.now())).toBe("missing");
  });

  it("returns missing when now is nonfinite", () => {
    expect(sampleState("2024-01-01T00:00:00Z", NaN)).toBe("missing");
  });
});

describe("percent", () => {
  it("returns 0% for zero", () => {
    expect(percent(0)).toBe("0%");
  });

  it("returns dash for invalid percentage", () => {
    expect(percent(101)).toBe("\u2014");
  });

  it("returns dash for negative percentage", () => {
    expect(percent(-1)).toBe("\u2014");
  });

  it("returns dash for null", () => {
    expect(percent(null)).toBe("\u2014");
  });

  it("returns dash for undefined", () => {
    expect(percent(undefined)).toBe("\u2014");
  });

  it("returns dash for NaN", () => {
    expect(percent(NaN)).toBe("\u2014");
  });

  it("returns dash for Infinity", () => {
    expect(percent(Infinity)).toBe("\u2014");
  });

  it("returns dash for -Infinity", () => {
    expect(percent(-Infinity)).toBe("\u2014");
  });

  it("returns max 100% for 100", () => {
    expect(percent(100)).toBe("100%");
  });

  it("rounds one decimal place", () => {
    expect(percent(31.55)).toBe("31.6%");
  });
});

describe("gib", () => {
  it("formats 64 GiB exactly", () => {
    expect(gib(64 * 2 ** 30)).toBe("64 GiB");
  });

  it("formats 1.5 GiB", () => {
    expect(gib(1.5 * 2 ** 30)).toBe("1.5 GiB");
  });

  it("returns 0 GiB for zero", () => {
    expect(gib(0)).toBe("0 GiB");
  });

  it("returns less-than for positive tiny value", () => {
    expect(gib(1)).toBe("<0.1 GiB");
  });

  it("returns dash for null", () => {
    expect(gib(null)).toBe("\u2014");
  });

  it("returns dash for undefined", () => {
    expect(gib(undefined)).toBe("\u2014");
  });

  it("returns dash for negative value", () => {
    expect(gib(-1)).toBe("\u2014");
  });

  it("returns dash for NaN", () => {
    expect(gib(NaN)).toBe("\u2014");
  });
});

describe("swapText", () => {
  it("shows MiB below a GiB", () => {
    expect(swapText(512 * 1024 * 1024)).toBe("512 MiB");
  });

  it("shows one GiB", () => {
    expect(swapText(1 * 2 ** 30)).toBe("1 GiB");
  });

  it("returns 0 MiB for zero", () => {
    expect(swapText(0)).toBe("0 MiB");
  });

  it("returns less-than for below 1 MiB", () => {
    expect(swapText(512 * 1024)).toBe("<1 MiB");
  });

  it("returns dash for null", () => {
    expect(swapText(null)).toBe("\u2014");
  });

  it("returns dash for undefined", () => {
    expect(swapText(undefined)).toBe("\u2014");
  });

  it("returns dash for negative value", () => {
    expect(swapText(-1)).toBe("\u2014");
  });
});

describe("fraction", () => {
  it("returns 0 for zero value", () => {
    expect(fraction(0, 100)).toBe(0);
  });

  it("returns 25 for a quarter", () => {
    expect(fraction(25, 100)).toBe(25);
  });

  it("returns 100 for full total", () => {
    expect(fraction(100, 100)).toBe(100);
  });

  it("returns null for invalid fractional sizes", () => {
    expect(fraction(1.5, 100)).toBeNull();
  });

  it("returns null for missing total", () => {
    expect(fraction(50, null)).toBeNull();
  });

  it("returns null for missing value", () => {
    expect(fraction(null, 100)).toBeNull();
  });

  it("returns null for negative value", () => {
    expect(fraction(-1, 100)).toBeNull();
  });

  it("returns null for NaN value", () => {
    expect(fraction(NaN, 100)).toBeNull();
  });

  it("returns null for zero total", () => {
    expect(fraction(1, 0)).toBeNull();
  });

  it("returns null when value exceeds denominator", () => {
    expect(fraction(101, 100)).toBeNull();
  });
});
