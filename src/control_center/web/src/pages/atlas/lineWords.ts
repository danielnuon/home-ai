/** @file Utility functions for formatting line words and place names in the Atlas UI. */

/**
 * Converts a single line string for display.
 *
 * - Replaces a leading "next_action: " with "next step: ".
 * - Formats "due: YYYY-MM-DD" using Intl.DateTimeFormat in UTC.
 * - Returns a no-break space for empty input.
 * - Preserves all other text verbatim.
 */
export function lineWords(line: string): string {
  if (line === "") {
    return "\u00A0";
  }

  let result = line;

  if (result.startsWith("next_action: ")) {
    result = "next step: " + result.slice("next_action: ".length);
  }

  const dueMatch = result.match(/^due: (\d{4}-\d{2}-\d{2})$/);
  if (dueMatch) {
    const dateStr = dueMatch[1];
    const date = new Date(dateStr + "T00:00:00Z");

    if (
      !Number.isNaN(date.getTime()) &&
      date.getUTCFullYear() === Number(dateStr.slice(0, 4)) &&
      date.getUTCMonth() === Number(dateStr.slice(5, 7)) - 1 &&
      date.getUTCDate() === Number(dateStr.slice(8, 10))
    ) {
      const formatter = new Intl.DateTimeFormat("en-US", {
        weekday: "long",
        month: "long",
        day: "numeric",
        timeZone: "UTC",
      });
      result = "due: " + formatter.format(date);
    }
  }

  return result;
}

/**
 * Returns a display name for the first segment of a relation path.
 *
 * - "Quick notes" for first folder captures.
 * - "Notes" for notes.
 * - "Projects" for projects.
 * - Otherwise the plain first segment.
 */
export function placeWords(rel: string): string {
  const segments = rel.split("/");
  const first = segments[0] ?? "";

  if (first === "captures") {
    return "Quick notes";
  }

  if (first === "notes") {
    return "Notes";
  }

  if (first === "projects") {
    return "Projects";
  }

  return first;
}
