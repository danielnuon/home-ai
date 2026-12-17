/**
 * @file Reports corners that are not concentric (spec 7.12, "Corners"; decision 252).
 *
 * A rounded shape that sits near the corner of another rounded shape must share its centre:
 * its radius is the outer radius minus the gap between them, never more, and never less than
 * `MIN` unless the gap swallows the outer curve entirely. A larger inner radius looks flared,
 * a smaller one pinched. Capsules (pills) and circles are fixed shapes and are not checked.
 *
 * It opens every page of the in-browser preview (`make preview`) on a phone and a desktop, finds
 * each painted element whose corner sits within `NEAR` of a painted, rounded ancestor's corner,
 * and fails when the inner radius is off by more than `TOLERANCE`.
 *
 * Usage: node scripts/check-corners.mjs [page …]. BRAIN_PREVIEW overrides the preview file.
 */
/* global document, getComputedStyle -- the audit runs in the page */
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const WEB = fileURLToPath(new URL("..", import.meta.url));
const PREVIEW = process.env.BRAIN_PREVIEW ?? `${WEB}dist-preview/brain-preview.html`;
const SETTLE_MS = 900;

function pages() {
  const source = readFileSync(`${WEB}src/routes.tsx`, "utf8");
  const routes = [...source.matchAll(/route\(\s*"([^"]+)"/g)].map((match) => match[1]);
  return routes.filter((path) => !path.includes(":"));
}

function hashFor(path) {
  if (path === "/") return "#today";
  if (path === "/settings") return "#preferences";
  return `#${path.replace(/^\//, "")}`;
}

/** Runs in the page: every non-concentric corner, as { who, inner, outer, gap, want }. */
function audit({ NEAR, MIN, TOLERANCE }) {
  const painted = (style) =>
    style.borderTopWidth !== "0px" ||
    style.backgroundImage !== "none" ||
    !/rgba\(.*, 0\)|transparent/.test(style.backgroundColor) ||
    style.overflow !== "visible";
  const radius = (el, style, rect) =>
    Math.min(parseFloat(style.borderTopLeftRadius) || 0, rect.width / 2, rect.height / 2);
  const isFixed = (r, rect) => r >= Math.min(rect.width, rect.height) / 2 - 0.5;
  const name = (el) => el.tagName.toLowerCase() + [...el.classList].map((c) => `.${c}`).join("");
  const found = [];
  for (const el of document.querySelectorAll("body *")) {
    const style = getComputedStyle(el);
    if (style.display === "none" || style.visibility === "hidden" || !painted(style)) continue;
    const rect = el.getBoundingClientRect();
    if (rect.width < 12 || rect.height < 12) continue;
    const r = radius(el, style, rect);
    if (r <= 0 || isFixed(r, rect)) continue;
    let parent = el.parentElement;
    while (parent && parent !== document.body) {
      const ps = getComputedStyle(parent);
      const pr = parent.getBoundingClientRect();
      const R = radius(parent, ps, pr);
      if (R > 0 && painted(ps)) {
        const gaps = [
          [rect.left - pr.left, rect.top - pr.top],
          [pr.right - rect.right, rect.top - pr.top],
          [rect.left - pr.left, pr.bottom - rect.bottom],
          [pr.right - rect.right, pr.bottom - rect.bottom],
        ].filter(
          ([x, y]) => x >= -0.5 && y >= -0.5 && x <= NEAR && y <= NEAR && Math.abs(x - y) <= 4,
        );
        if (gaps.length && !isFixed(R, pr)) {
          const gap = Math.min(...gaps.map(([x, y]) => Math.max(x, y)));
          const ideal = R - gap;
          const want = ideal < MIN ? Math.min(MIN, Math.max(ideal, 0)) : ideal;
          const bad =
            ideal < MIN
              ? r > MIN + TOLERANCE || (ideal > 0 && r < ideal - TOLERANCE)
              : Math.abs(r - want) > TOLERANCE;
          if (bad)
            found.push({
              who: name(el),
              inner: Math.round(r),
              outer: `${name(parent)} ${Math.round(R)}`,
              gap: Math.round(gap),
              want: Math.round(want),
            });
        }
        break;
      }
      parent = parent.parentElement;
    }
  }
  return found;
}

const only = process.argv.slice(2);
const browser = await chromium.launch();
const results = new Map();
for (const [label, options] of [
  [
    "phone",
    { viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, isMobile: true, hasTouch: true },
  ],
  ["desktop", { viewport: { width: 1360, height: 900 }, deviceScaleFactor: 1 }],
]) {
  const context = await browser.newContext(options);
  const page = await context.newPage();
  for (const path of only.length ? only : pages()) {
    await page.goto("about:blank");
    await page.goto(`file://${PREVIEW}${hashFor(path)}`);
    await page.waitForTimeout(SETTLE_MS);
    for (const hit of await page.evaluate(audit, { NEAR: 28, MIN: 4, TOLERANCE: 1.5 })) {
      const key = `${hit.who} in ${hit.outer} (gap ${hit.gap}): ${hit.inner} → ${hit.want}`;
      results.set(key, [...(results.get(key) ?? []), `${label} ${path}`]);
    }
  }
  await context.close();
}
await browser.close();
for (const [key, where] of results)
  console.log(
    `${key}\n    ${[...new Set(where)].slice(0, 4).join(", ")}${where.length > 4 ? ` …+${where.length - 4}` : ""}`,
  );
console.log(`${results.size} corner${results.size === 1 ? "" : "s"} not concentric`);
process.exitCode = results.size ? 1 : 0;
