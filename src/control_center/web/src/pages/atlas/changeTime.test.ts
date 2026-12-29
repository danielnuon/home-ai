/** @file Tests for the changeTime local time formatting function. */

import { describe, expect, it } from "vitest";
import { changeTime } from "./changeTime";

/** Verify same-day formatting returns Today with time. */
describe("changeTime", () => {
  it("returns Today for same day", () => {
    const now = new Date(2026, 11, 20, 14, 30).toISOString();
    const at = new Date(2026, 11, 20, 9, 15).toISOString();
    expect(changeTime(at, new Date(now))).toBe("Today, 9:15 AM");
  });

  it("returns Yesterday across a New Year boundary", () => {
    const now = new Date(2027, 0, 1, 10, 0).toISOString();
    const at = new Date(2026, 11, 31, 22, 0).toISOString();
    expect(changeTime(at, new Date(now))).toBe("Yesterday, 10:00 PM");
  });

  it("returns full date for Sunday December 20 2026", () => {
    const now = new Date(2026, 11, 21, 8, 0).toISOString();
    const at = new Date(2026, 11, 20, 12, 0).toISOString();
    expect(changeTime(at, new Date(now))).toBe("Sunday, December 20, 12:00 PM");
  });

  it("formats leading zero minutes", () => {
    const now = new Date(2026, 11, 20, 12, 0).toISOString();
    const at = new Date(2026, 11, 20, 9, 5).toISOString();
    expect(changeTime(at, new Date(now))).toBe("Today, 9:05 AM");
  });

  it("formats noon as PM", () => {
    const now = new Date(2026, 11, 20, 12, 30).toISOString();
    const at = new Date(2026, 11, 20, 12, 0).toISOString();
    expect(changeTime(at, new Date(now))).toBe("Today, 12:00 PM");
  });

  it("formats midnight as AM", () => {
    const now = new Date(2026, 11, 20, 0, 30).toISOString();
    const at = new Date(2026, 11, 20, 0, 0).toISOString();
    expect(changeTime(at, new Date(now))).toBe("Today, 12:00 AM");
  });

  it("returns full date for more than one day old", () => {
    const now = new Date(2026, 11, 22, 10, 0).toISOString();
    const at = new Date(2026, 11, 18, 9, 30).toISOString();
    expect(changeTime(at, new Date(now))).toBe(
      "Friday, December 18, 9:30 AM",
    );
  });

  it("returns empty string for invalid input", () => {
    const now = new Date(2026, 11, 20, 10, 0).toISOString();
    expect(changeTime("not-a-date", new Date(now))).toBe("");
  });
});
