/**
 * @file The service worker's offline copy of the app follows updates (public/sw.js).
 */
import { readFileSync } from "node:fs";
import { expect, test, vi } from "vitest";

type Handler = (event: object) => void;

/** Runs the worker's script against a fake cache and network, and returns ways to drive it. */
function startWorker(network: (path: string) => Promise<Response>) {
  const kept = new Map<string, Response>();
  const pathOf = (key: string | { url: string }) =>
    new URL(typeof key === "string" ? key : key.url, "http://brain").pathname;
  const cache = {
    match: (key: string) => Promise.resolve(kept.get(pathOf(key))?.clone()),
    put: (key: string, value: Response) => Promise.resolve(void kept.set(pathOf(key), value)),
    add: async (key: string) => void kept.set(pathOf(key), await network(pathOf(key))),
  };
  const caches = { open: () => Promise.resolve(cache), match: cache.match };
  const handlers = new Map<string, Handler>();
  const self = {
    location: { origin: "http://brain" },
    addEventListener: (name: string, handler: Handler) => handlers.set(name, handler),
  };
  const script = readFileSync("public/sw.js", "utf8");
  new Function("self", "caches", "fetch", script)(self, caches, (request: { url: string }) =>
    network(pathOf(request)),
  );
  const visit = async (path: string): Promise<string> => {
    const work: Promise<unknown>[] = [];
    let shown: Promise<Response> = Promise.reject(new Error("not answered"));
    shown.catch(() => undefined);
    handlers.get("fetch")?.({
      request: { url: `http://brain${path}`, method: "GET", mode: "navigate" },
      waitUntil: (job: Promise<unknown>) => work.push(job),
      respondWith: (response: Promise<Response>) => (shown = response),
    });
    const text = await (await shown).text();
    await Promise.all(work);
    return text;
  };
  return { visit, kept };
}

const html = (body: string) => new Response(body, { headers: { "content-type": "text/html" } });

test("offline, Brain opens the version last used online, with its files", async () => {
  let version = "one";
  const network = vi.fn((path: string) =>
    Promise.resolve(
      path.startsWith("/assets/")
        ? new Response(path)
        : html(`<script src="/assets/${version}.js">`),
    ),
  );
  const { visit, kept } = startWorker(network);
  await visit("/");
  version = "two";
  await visit("/chat");
  network.mockImplementation(() => Promise.reject(new TypeError("offline")));
  expect(await visit("/approvals")).toContain("/assets/two.js");
  expect(kept.has("/assets/two.js")).toBe(true);
});

test("an error page or a missing file never replaces the kept version", async () => {
  let broken = false;
  const network = (path: string) => {
    if (!broken) return Promise.resolve(path === "/" ? html("good") : new Response(path));
    if (path.startsWith("/assets/")) return Promise.reject(new TypeError("dropped"));
    return Promise.resolve(html(`<script src="/assets/new.js">`));
  };
  const { visit, kept } = startWorker(network);
  await visit("/");
  broken = true;
  await visit("/chat");
  expect(await kept.get("/")?.clone().text()).toBe("good");
});
