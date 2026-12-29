/**
 * @file Format actual Mac readings, missing sensors and sample time on a phone.
 */

/**
 * Classify sample freshness: "fresh", "stale" or "missing".
 * Missing when stamp is absent/invalid, now is nonfinite, stamp has no Z/UTC offset,
 * or timestamp is more than 5 seconds ahead. Stale when older than 90 seconds.
 */
export function sampleState(
  stamp: string | null | undefined,
  now: number,
): "fresh" | "stale" | "missing" {
  if (!stamp || !Number.isFinite(now)) {
    return "missing";
  }
  const ts = Date.parse(stamp);
  if (Number.isNaN(ts)) {
    return "missing";
  }
  if (!stamp.endsWith("Z") && !stamp.includes("+") && !stamp.match(/-[0-9]{2}:[0-9]{2}$/)) {
    return "missing";
  }
  const diff = ts - now;
  if (diff > 5000) {
    return "missing";
  }
  if (diff < -90000) {
    return "stale";
  }
  return "fresh";
}

/**
 * Format a percentage string, or a dash for invalid/out-of-range values.
 * Shows at most one decimal place (e.g. 0%, 31.5%, 100%).
 */
export function percent(value: number | null | undefined): string {
  if (value == null || typeof value !== "number" || !Number.isFinite(value)) {
    return "\u2014";
  }
  if (value < 0 || value > 100) {
    return "\u2014";
  }
  return `${value.toFixed(1)}%`;
}

/**
 * Format a byte count in GiB, or a dash for invalid inputs.
 * Requires a non-negative safe-integer byte value.
 */
export function gib(value: number | null | undefined): string {
  if (
    value == null ||
    typeof value !== "number" ||
    !Number.isSafeInteger(value) ||
    value < 0
  ) {
    return "\u2014";
  }
  const giB = 2 ** 30;
  if (value === 0) {
    return "0 GiB";
  }
  const giBValue = value / giB;
  if (giBValue < 0.1) {
    return "<0.1 GiB";
  }
  return `${giBValue.toFixed(1)} GiB`;
}

/**
 * Compute an unrounded 0..100 percent from value and total.
 * Returns null for missing, invalid, nonpositive total or value > total.
 */
export function fraction(
  value: number | null | undefined,
  total: number | null | undefined,
): number | null {
  if (
    value == null ||
    total == null ||
    typeof value !== "number" ||
    typeof total !== "number" ||
    !Number.isSafeInteger(value) ||
    !Number.isSafeInteger(total) ||
    value < 0 ||
    total <= 0 ||
    value > total
  ) {
    return null;
  }
  return (value / total) * 100;
}

/**
 * Format swap space in MiB or GiB, or a dash for invalid inputs.
 * Accepts the same byte inputs as gib.
 */
export function swapText(value: number | null | undefined): string {
  const miB = 1024 * 1024;
  const giB = 2 ** 30;
  if (
    value == null ||
    typeof value !== "number" ||
    !Number.isSafeInteger(value) ||
    value < 0
  ) {
    return "\u2014";
  }
  if (value === 0) {
    return "0 MiB";
  }
  if (value < miB) {
    return "<1 MiB";
  }
  if (value < giB) {
    return `${Math.round(value / miB)} MiB`;
  }
  return gib(value);
}
