/**
 * @file Fails when anything in Brain appears, disappears or is replaced in a single frame
 * (spec 7.12, 7.14 "Continuity"; decisions 128 and 204).
 *
 * jsdom has no layout and no animation, so the unit tests can't see a flash; a real browser can.
 * This script opens the in-browser preview (`make preview`; the app itself on the shared mock
 * world, fresh on every load) and watches the document while it opens every page and presses
 * every control on it, and then every item of a menu or sheet that control opens. A visible
 * element added at full opacity with nothing fading or moving it in is a flash; so is a visible
 * element removed while still fully opaque. Pages come from `src/routes.tsx`, so a new page is
 * checked as soon as it has a route.
 *
 * It runs twice: on a desktop with full motion, and on a phone with Reduce Motion, where fades
 * must remain even though movement is dropped. Each run pins the page's clock (`Date`; timers
 * and animations keep running), so the result does not depend on when the check runs: the
 * desktop at 11:00 on a weekday, the phone at 23:30, inside the mock world's quiet hours
 * (22:00–06:00 Pacific), so the night state (its banner) is checked on every run too. An element that moves from one place to another
 * by a shared layout animation (the navigation's pill) is marked `data-motion="glide"` and
 * skipped. Typing into fields and dragging are not exercised.
 *
 * Usage: node scripts/check-motion.mjs [page …]. BRAIN_PREVIEW overrides the preview file;
 * MOTION_WORKERS sets how many pages are checked at once (default 4). MOTION_SHARD=k/n checks
 * only the k-th of n slices, so CI can split the work across machines: every shard opens every
 * page to list its controls, then presses only the controls it owns. The n slices together check
 * exactly what one unsharded run checks, balanced control by control rather than page by page.
 */
/* global window, document, getComputedStyle, MutationObserver, innerWidth, innerHeight -- the observer runs in the page */
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const WEB = fileURLToPath(new URL("..", import.meta.url));
const PREVIEW = process.env.BRAIN_PREVIEW ?? `${WEB}dist-preview/brain-preview.html`;
const WORKERS = Number(process.env.MOTION_WORKERS ?? 4);
const SHARD = (process.env.MOTION_SHARD ?? "1/1").split("/").map(Number);
if (!(
  Number.isInteger(SHARD[0]) &&
  Number.isInteger(SHARD[1]) &&
  SHARD[0] >= 1 &&
  SHARD[0] <= SHARD[1]
))
  throw new Error(`MOTION_SHARD must be k/n with 1 ≤ k ≤ n, not "${process.env.MOTION_SHARD}"`);
const SETTLE_MS = 700;
const MAX_CONTROLS = 40;
const MAX_LAYER_ITEMS = 8;

/** Pages reached from another page rather than from a route of their own. */
const EXTRA = ["/work?view=boards", "/work/items/WI-0031", "/directory?view=org", "/docs/infra"];
const EXTRA_PAGES = [
  "/personal/home-auto",
  "/chat?view=memory",
  "/chat?lead=atlas&thread=TH-0216",
  "/chat?lead=atlas&thread=archived",
];

const CONTROLS = [
  "main button:not([disabled])",
  "main [role=tab]",
  "main [role=switch]",
  "main summary",
  ".top-bar button",
  ".wayfinder-fab",
].join(", ");

const LAYER_ITEMS = [
  ".menu-layer [role^=menuitem]",
  ".sheet-layer button:not([disabled])",
  ".sheet-layer [role=tab]",
  ".sheet-layer [role=switch]",
].join(", ");

const RUNS = [
  {
    name: "desktop",
    viewport: { width: 1280, height: 860 },
    reducedMotion: "no-preference",
    layers: true,
    now: "2026-12-02T19:00:00Z", // 11:00 Pacific, a Wednesday
  },
  {
    name: "phone, Reduce Motion",
    viewport: { width: 390, height: 844 },
    reducedMotion: "reduce",
    layers: false,
    now: "2026-12-03T07:30:00Z", // 23:30 Pacific, in quiet hours
  },
];

/** Every page with a route of its own, from the route table, plus the extras above. */
function pagePaths() {
  const source = readFileSync(`${WEB}src/routes.tsx`, "utf8");
  const routes = [...source.matchAll(/route\(\s*"([^"]+)"/g)].map((match) => match[1]);
  return [...routes.filter((path) => !path.includes(":")), ...EXTRA, ...EXTRA_PAGES];
}

/**
 * Whether this shard owns a piece of work. A piece goes to a shard by a hash of its own name
 * (run, page, control), not by its position in a list, so every shard agrees on who owns what
 * even if one sees a page differently, and the n shards together cover every piece exactly once.
 */
function owns(...key) {
  const [k, n] = SHARD;
  let hash = 2166136261;
  for (const char of key.join("\u0000")) hash = Math.imul(hash ^ char.charCodeAt(0), 16777619);
  return (hash >>> 0) % n === k - 1;
}

/** The preview addresses pages by hash: `#work/items/WI-0031`, with Today and Settings renamed. */
function hashFor(path) {
  if (path === "/") return "#today";
  if (path === "/settings") return "#preferences";
  return `#${path.replace(/^\//, "")}`;
}

/**
 * Installed in the page before the app starts: records every flash in `window.__flashes`.
 * `window.__remember()` notes what is visible now, so a removal can be judged later.
 */
function observer() {
  const flashes = [];
  const seen = new WeakSet();
  window.__flashes = flashes;
  window.__phase = "arrival";
  const MIN_AREA = 400;

  const running = (node) =>
    node.getAnimations().some((a) => a.playState === "running" || a.playState === "pending");
  const fading = (node) => parseFloat(getComputedStyle(node).opacity) < 0.99 || running(node);
  const painted = (node) => {
    const style = getComputedStyle(node);
    return (
      !/rgba\(0, 0, 0, 0\)|transparent/.test(style.backgroundColor) ||
      parseFloat(style.borderTopWidth) > 0 ||
      style.boxShadow !== "none"
    );
  };
  const visible = (node) => {
    const box = node.getBoundingClientRect();
    const width = Math.min(box.right, innerWidth) - Math.max(box.left, 0);
    const height = Math.min(box.bottom, innerHeight) - Math.max(box.top, 0);
    if (!(width > 0 && height > 0 && width * height >= MIN_AREA)) return false;
    // Something drawn over it, such as a swipe row's face over its buttons, hides it; an open
    // menu or a sheet's dimmed backdrop does not, so those are looked through.
    const x = Math.max(box.left, 0) + width / 2;
    const y = Math.max(box.top, 0) + height / 2;
    const top = document
      .elementsFromPoint(x, y)
      .find((hit) => node.contains(hit) || !hit.closest(".menu-layer, .sheet-layer"));
    return !top || node.contains(top) || top.contains(node);
  };
  // The document's own frame and the app's mount point arrive once, before there is anything to see.
  const FRAME = new Set(["HTML", "HEAD", "BODY", "SCRIPT", "STYLE", "LINK", "TITLE", "META"]);
  const exempt = (node) =>
    FRAME.has(node.tagName) ||
    node.id === "root" ||
    node.classList.contains("shell") ||
    node.closest('[data-motion], [aria-busy="true"]') !== null;
  /** Moving in: it or something above it is fading or moving, or it only frames what is. */
  const arriving = (node) => {
    for (let at = node; at && at.nodeType === 1; at = at.parentElement) {
      if (fading(at) || getComputedStyle(at).visibility === "hidden") return true;
    }
    return !painted(node) && [...node.querySelectorAll("*")].some(fading);
  };
  /** Moving out: it was left at no opacity, or something inside it was. */
  const left = (node) =>
    [node, ...node.querySelectorAll("*")].some(
      (at) => at.style && at.style.opacity !== "" && parseFloat(at.style.opacity) < 0.5,
    );
  const name = (node) => {
    const text = (node.getAttribute("aria-label") || node.textContent || "")
      .trim()
      .replace(/\s+/g, " ")
      .slice(0, 60);
    const classes = typeof node.className === "string" ? node.className.trim() : "";
    const parent = node.parentElement;
    const within =
      parent && typeof parent.className === "string" && parent.className
        ? ` in .${parent.className.trim().split(/\s+/).join(".")}`
        : "";
    return `<${node.tagName.toLowerCase()}${classes ? ` class="${classes}"` : ""}> "${text}"${within}`;
  };

  window.__remember = () => {
    for (const node of document.querySelectorAll("body *")) if (visible(node)) seen.add(node);
  };
  new MutationObserver((records) => {
    // React moves a reordered item by taking it out and putting it back; that is a glide, not a
    // flash, so a node that is still in the document after the batch is skipped.
    for (const record of records) {
      for (const node of record.addedNodes) {
        if (node.nodeType !== 1 || exempt(node)) continue;
        if (seen.has(node)) continue;
        if (visible(node) && !arriving(node))
          flashes.push({ phase: window.__phase, kind: "appeared", element: name(node) });
      }
      for (const node of record.removedNodes) {
        if (node.nodeType !== 1 || !seen.has(node) || node.isConnected) continue;
        if (node.classList.contains("page-arrival") || node.closest("[data-motion]")) continue;
        if (!left(node) && !arriving(record.target))
          flashes.push({ phase: window.__phase, kind: "vanished", element: name(node) });
      }
    }
  }).observe(document, { childList: true, subtree: true });
}

/** The visible elements matching `selector`, in document order. */
async function visibleOf(page, selector) {
  const found = [];
  for (const handle of await page.$$(selector)) {
    const box = await handle.boundingBox();
    if (box && box.width > 0 && box.height > 0) found.push(handle);
  }
  return found;
}

const labelOf = (handle) =>
  handle.evaluate((node) =>
    (node.getAttribute("aria-label") || node.textContent || "")
      .trim()
      .replace(/\s+/g, " ")
      .slice(0, 40),
  );

/** Opens `path` fresh and waits for its arrival to finish. */
async function open(page, path) {
  await page.goto("about:blank");
  await page.goto(`file://${PREVIEW}${hashFor(path)}`);
  await page.waitForSelector("main h1", { timeout: 10_000 });
  await page.waitForTimeout(SETTLE_MS);
}

/**
 * Presses the `index`th control, and then the `then`th item of what it opened if given. Returns
 * what flashed and how many items the control opened.
 */
async function press(page, path, index, then) {
  await open(page, path);
  await page.evaluate(() => {
    window.__flashes.length = 0;
    window.__phase = "press";
    window.__remember();
  });
  const control = (await visibleOf(page, CONTROLS))[index];
  if (!control) return { flashes: [], items: [] };
  await control.click({ timeout: 2_000 }).catch(() => undefined);
  await page.waitForTimeout(SETTLE_MS);
  const opened = await visibleOf(page, LAYER_ITEMS);
  const items = await Promise.all(opened.slice(0, MAX_LAYER_ITEMS).map(labelOf));
  if (then !== undefined && opened[then]) {
    await page.evaluate(() => window.__remember());
    await opened[then].click({ timeout: 2_000 }).catch(() => undefined);
    await page.waitForTimeout(SETTLE_MS);
  }
  await page.evaluate(() => window.__remember());
  await page.keyboard.press("Escape");
  await page.waitForTimeout(SETTLE_MS);
  return { flashes: await page.evaluate(() => window.__flashes.splice(0)), items };
}

/**
 * The controls worth pressing: the same control on every row of a list ("More actions for …",
 * "Approve") behaves the same, so only its first two are pressed.
 */
function distinct(labels) {
  const counts = new Map();
  return [...labels.keys()].filter((index) => {
    const kind = labels[index].split(" ").slice(0, 3).join(" ");
    counts.set(kind, (counts.get(kind) ?? 0) + 1);
    return counts.get(kind) <= 2;
  });
}

/**
 * Opens one page and lists the controls worth pressing. Returns the page's arrival flashes if
 * this shard owns its arrival, and the presses this shard owns.
 */
async function survey(context, path, run) {
  const page = await context.newPage();
  page.on("dialog", (dialog) => void dialog.dismiss());
  await open(page, path);
  const arrival = await page.evaluate(() => window.__flashes.splice(0));
  const labels = await Promise.all((await visibleOf(page, CONTROLS)).map(labelOf));
  await page.close();
  const flashes = owns(run.name, path) ? arrival : [];
  const presses = distinct(labels)
    .slice(0, MAX_CONTROLS)
    .filter((index) => owns(run.name, path, index, labels[index]))
    .map((index) => ({ path, index, label: labels[index] }));
  return { flashes, presses };
}

/** Presses one control, and then each item of what it opens on a run that checks layers. */
async function check(context, { path, index, label }, run) {
  const page = await context.newPage();
  page.on("dialog", (dialog) => void dialog.dismiss());
  const found = [];
  const note = (action, flashes) => flashes.forEach((flash) => found.push({ action, ...flash }));
  const { flashes, items } = await press(page, path, index);
  note(`pressing "${label}"`, flashes);
  if (run.layers)
    for (const [then, item] of items.entries())
      note(`pressing "${label}", then "${item}"`, (await press(page, path, index, then)).flashes);
  await page.close();
  return found;
}

/** Runs `task` over `items` with WORKERS at a time. */
async function pool(items, task) {
  const queue = [...items];
  const worker = async () => {
    for (let item = queue.shift(); item; item = queue.shift()) await task(item);
  };
  await Promise.all(Array.from({ length: WORKERS }, worker));
}

const only = process.argv.slice(2);
const paths = only.length > 0 ? only : pagePaths();
const browser = await chromium.launch();
const flashes = [];
let pressed = 0;
for (const run of RUNS) {
  const context = await browser.newContext({
    viewport: run.viewport,
    reducedMotion: run.reducedMotion,
  });
  await context.clock.setFixedTime(new Date(run.now));
  await context.addInitScript(observer);
  const found = new Map(paths.map((path) => [path, []]));
  const presses = [];
  await pool(paths, async (path) => {
    const result = await survey(context, path, run);
    found
      .get(path)
      .push(...result.flashes.map((flash) => ({ action: "opening the page", ...flash })));
    presses.push(...result.presses);
  });
  pressed += presses.length;
  await pool(presses, async (control) => {
    const result = await check(context, control, run);
    found.get(control.path).push(...result);
    // Reported as each control finishes, so a long run shows its findings as it goes.
    for (const flash of result)
      process.stderr.write(
        `\n✗ ${control.path} (${run.name}), ${flash.action}: ${flash.element} ${flash.kind} in one frame\n`,
      );
  });
  for (const [path, list] of found) {
    process.stdout.write(`${list.length === 0 ? "✓" : "✗"} ${path} (${run.name})\n`);
    flashes.push(...list.map((flash) => ({ where: `${path} (${run.name})`, ...flash })));
  }
  await context.close();
}
await browser.close();

const slice = SHARD[1] > 1 ? ` (shard ${SHARD.join("/")}: ${pressed} controls)` : "";
process.stdout.write(
  `Checked ${paths.length} pages × ${RUNS.length} runs${slice}: ${flashes.length} flashes.\n`,
);
if (flashes.length > 0) process.exit(1);
