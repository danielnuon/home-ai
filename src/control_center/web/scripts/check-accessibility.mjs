/**
 * @file Runs axe-core on every page in a real browser, in Day and Night and at phone and desktop
 * widths, and fails on any WCAG 2.2 AA violation, colour contrast included (spec 17.16).
 *
 * jsdom can't compute colour, so the unit tests can't check contrast; this script can. It expects
 * Brain to be serving the built app on mock backends at BRAIN_URL (`make a11y` starts one).
 * Pages come from the sidebar, so a new page is checked as soon as it is in the navigation.
 */
/* global window, document -- the axe.run callback below runs in the page, not in Node */
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { chromium } from "playwright";

const BASE = process.env.BRAIN_URL ?? "http://127.0.0.1:8406";
const AXE_SOURCE = readFileSync(createRequire(import.meta.url).resolve("axe-core"), "utf8");
const WCAG_AA = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

/** Pages reachable from search or a link rather than the sidebar. */
const UNLISTED = [
  "/more",
  "/voice",
  "/voice?try=microphone",
  "/idea-chats",
  "/media?show=queue",
  "/media?show=failed",
  "/media?show=all&picture=img-mock-3",
  "/chat?lead=atlas&thread=TH-0216",
  "/chat?lead=atlas&thread=archived",
  "/chat?lead=atlas&thread=deleted",
  "/search?q=patel",
  "/docs/infra",
  "/trash",
  "/offline",
  "/library",
  "/work?view=boards",
  "/work/items/WI-0031",
  "/directory?view=org",
];

const THEMES = /** @type {const} */ (["light", "dark"]);
const VIEWPORTS = {
  phone: { width: 390, height: 844 },
  desktop: { width: 1440, height: 900 },
};

/** Collects every sidebar link from the desktop layout. */
async function pagePaths(browser) {
  const page = await browser.newPage({ viewport: VIEWPORTS.desktop });
  await page.goto(BASE, { waitUntil: "networkidle" });
  const links = await page.$$eval("nav a.nav-item", (anchors) =>
    anchors.map((anchor) => new URL(anchor.href).pathname),
  );
  await page.close();
  return [...new Set([...links, ...UNLISTED])];
}

/** Opens `path` in one theme and width, waits for data, and returns axe's violations. */
async function scan(context, path) {
  const page = await context.newPage();
  await page.goto(BASE + path, { waitUntil: "networkidle" });
  // Lazy pages show a placeholder until their chunk and data arrive.
  await page.waitForSelector("main h1", { timeout: 10_000 });
  // Content fades in over 240 ms even with Reduce Motion, and a busy machine can still be drawing it
  // here. Half-faded text fails on contrast, so let every fade that ends come to its end.
  await page.waitForFunction(
    () =>
      document
        .getAnimations()
        .every(
          (a) => a.playState !== "running" || a.effect.getComputedTiming().endTime === Infinity,
        ),
    null,
    { timeout: 10_000 },
  );
  await page.addScriptTag({ content: AXE_SOURCE });
  const violations = await page.evaluate(
    (tags) =>
      window.axe
        .run(document, { runOnly: { type: "tag", values: tags } })
        .then((results) => results.violations),
    WCAG_AA,
  );
  await page.close();
  return violations;
}

/** Prints one violation with the elements it found, a few at most. */
function report(where, violation) {
  process.stderr.write(`\n✗ ${where}: ${violation.id} (${violation.impact}) ${violation.help}\n`);
  for (const node of violation.nodes.slice(0, 5)) {
    process.stderr.write(
      `    ${node.target.join(" ")}\n      ${node.failureSummary.split("\n").join("\n      ")}\n`,
    );
  }
}

const browser = await chromium.launch();
const paths = await pagePaths(browser);
/** Scans every page in one theme and width; the four combinations run side by side. */
async function scanAll(colorScheme, width, viewport) {
  // bypassCSP lets the axe script in; Brain's policy rightly refuses inline scripts.
  const context = await browser.newContext({
    colorScheme,
    viewport,
    reducedMotion: "reduce",
    bypassCSP: true,
  });
  let found = 0;
  for (const path of paths) {
    const violations = await scan(context, path);
    violations.forEach((violation) => report(`${path} ${colorScheme} ${width}`, violation));
    found += violations.length;
  }
  await context.close();
  return found;
}
const counts = await Promise.all(
  THEMES.flatMap((colorScheme) =>
    Object.entries(VIEWPORTS).map(([width, viewport]) => scanAll(colorScheme, width, viewport)),
  ),
);

/**
 * Whether a short message with Undo stands on a phone's screen. It is drawn outside the frame, where
 * a size defined on the frame is unknown, and for two days it landed below the screen unnoticed.
 */
async function toastIsOnScreen() {
  const page = await browser.newPage({ viewport: VIEWPORTS.phone, reducedMotion: "reduce" });
  await page.goto(`${BASE}/chat?lead=atlas`, { waitUntil: "networkidle" });
  await page.locator(".thread-item .more-button").first().click();
  await page.getByRole("menuitem", { name: "Archive" }).click();
  const undo = page.locator(".toast").getByRole("button", { name: "Undo" });
  const box = await undo.boundingBox();
  const seen = box !== null && box.y >= 0 && box.y + box.height <= VIEWPORTS.phone.height;
  if (seen)
    await undo.click(); // leaves the mock world as it was
  else process.stderr.write(`\n✗ A toast's Undo is off a phone's screen: ${JSON.stringify(box)}\n`);
  await page.close();
  return seen;
}
const failures =
  counts.reduce((sum, count) => sum + count, 0) + ((await toastIsOnScreen()) ? 0 : 1);
await browser.close();

process.stdout.write(
  `Checked ${paths.length} pages × ${THEMES.length} themes × ${Object.keys(VIEWPORTS).length} widths: ${failures} violations.\n`,
);
if (failures > 0) process.exit(1);
