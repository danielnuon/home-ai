/**
 * @file Today's layout: moves, sizes and visibility, and reading whatever storage holds.
 */
import { expect, test } from "vitest";
import {
  DEFAULT_LAYOUT,
  hideWidget,
  moveWidget,
  parseLayout,
  placeAt,
  resizeWidget,
  showWidget,
  sizeOf,
  visible,
} from "./homeLayout";

/** The layout without the temporary build widgets (decision 249), as it will be after the build. */
const BASE = hideWidget(hideWidget(DEFAULT_LAYOUT, "build"), "agents");

test("while the system is built, the build widgets lead; then needs and live", () => {
  expect(visible(DEFAULT_LAYOUT).slice(0, 4)).toEqual(["build", "agents", "needs", "live"]);
  expect(visible(BASE).slice(0, 2)).toEqual(["needs", "live"]);
});

test("moving and dropping reorder only the visible widgets", () => {
  expect(visible(moveWidget(BASE, "live", -1)).slice(0, 2)).toEqual(["live", "needs"]);
  expect(moveWidget(BASE, "needs", -1)).toBe(BASE);
  expect(visible(placeAt(BASE, "needs", "agenda")).slice(0, 3)).toEqual([
    "live",
    "agenda",
    "needs",
  ]);
  expect(visible(placeAt(BASE, "systems", "needs"))[0]).toBe("systems");
});

test("Needs you is pinned, and a widget takes only the sizes it supports", () => {
  expect(hideWidget(DEFAULT_LAYOUT, "needs")).toBe(DEFAULT_LAYOUT);
  expect(sizeOf(resizeWidget(DEFAULT_LAYOUT, "needs", "s"), "needs")).toBe("m");
  expect(sizeOf(resizeWidget(DEFAULT_LAYOUT, "systems", "l"), "systems")).toBe("l");
});

test("a removed widget comes back at the end", () => {
  const hidden = hideWidget(DEFAULT_LAYOUT, "team");
  expect(visible(hidden)).not.toContain("team");
  expect(visible(showWidget(hidden, "team")).at(-1)).toBe("team");
});

test("reading storage repairs anything unexpected", () => {
  expect(parseLayout(null)).toBe(DEFAULT_LAYOUT);
  expect(parseLayout("not json")).toBe(DEFAULT_LAYOUT);
  const stored = parseLayout(
    JSON.stringify({
      order: ["live", "gone", "needs"],
      hidden: ["needs"],
      size: { live: "s", systems: "l" },
    }),
  );
  // Unknown ids drop, pinned widgets cannot hide, new widgets join hidden (temporary build widgets
  // join at the top), bad sizes are ignored.
  expect(visible(stored)).toEqual(["build", "agents", "live", "needs"]);
  expect(stored.hidden).toContain("systems");
  expect(stored.size).toEqual({ systems: "l" });
});

test("a build widget the Owner removed stays removed", () => {
  const stored = parseLayout(JSON.stringify(BASE));
  expect(visible(stored)).toEqual(visible(BASE));
  expect(stored.hidden).toEqual(expect.arrayContaining(["build", "agents"]));
});
