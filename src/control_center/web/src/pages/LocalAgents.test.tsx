/**
 * @file Jobs: the deck, the eight numbers, the working cards and every list open the job they show;
 * private jobs stay private; a stale report is flagged; and nothing changes the queue (decisions
 * 230, 257).
 */
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import type { LocalQueueOverview, QueueRun, QueueTask } from "../api/types";
import { fakeServer, renderPage } from "../test/render";
import { jobsFor } from "./agents/JobLists";
import { pace } from "./agents/Numbers";
import { commandLine, routeLine } from "./agents/Timeline";
import {
  ago,
  crew,
  outcome,
  roughly,
  startsByItself,
  titleOf,
  waitsFor,
  whyFailed,
} from "./agents/words";
import LocalAgents from "./LocalAgents";
import * as queries from "../api/queries";
import * as gates from "../components/BuildGate";

const NOW = new Date().toISOString();

const task = (overrides: Partial<QueueTask>): QueueTask => ({
  id: "t1",
  title: "A task",
  state: "pending",
  data_class: "public",
  job: "code",
  persona: null,
  held: false,
  waiting: null,
  depends_on: [],
  priority: 50,
  attempts: 0,
  max_attempts: 2,
  minutes: 30,
  branch: null,
  replaced_by: [],
  note: "",
  started: null,
  updated: NOW,
  worker: null,
  overdue: false,
  last_attempt: null,
  ...overrides,
});

const overview = (overrides: Partial<LocalQueueOverview> = {}): LocalQueueOverview => ({
  available: true,
  problem: null,
  updated: NOW,
  stale: false,
  counts: { running: 1, review: 1, blocked: 1, pending: 1, done: 1, superseded: 1 },
  tasks: [
    task({ id: "i1", title: "Create an idea", state: "running", attempts: 1, started: NOW }),
    task({ id: "wi2", title: "List work items", state: "review", branch: "local/wi2" }),
    task({
      id: "p2",
      title: "Parse OFX",
      state: "blocked",
      attempts: 2,
      note: "prompt outgrew the CODE context",
      last_attempt: {
        ok: false,
        exit_status: "LimitsExceeded",
        steps: 60,
        minutes: 30,
        note: "",
        time: NOW,
      },
    }),
    task({
      id: "i2",
      title: "List ideas",
      depends_on: ["i1"],
      waiting: "waits for i1 (running)",
    }),
    task({ id: "wi1", title: "Create a work item", state: "done" }),
    task({
      id: "p1",
      title: "Parse bank CSVs",
      state: "superseded",
      attempts: 2,
      replaced_by: ["p1a", "p1b"],
    }),
  ],
  finished_total: 2,
  build_counts: null,
  events: [{ time: NOW, task: "i1", event: "claimed", note: "attempt 1" }],
  workers: 2,
  workers_pinned: null,
  workers_reason: null,
  workers_since: null,
  activity: [
    { hour: NOW, started: 2, finished: 3, failed: 1, ran: 1, minutes: 20 },
    {
      hour: new Date(Date.now() - 3600_000).toISOString(),
      started: 1,
      finished: 1,
      failed: 0,
      ran: 1,
      minutes: 40,
    },
  ],
  reviews: [{ name: "REVIEW-phase11", text: "# Phase 11\n- local/wi2" }],
  ...overrides,
});

const run = (overrides: Partial<QueueRun> = {}): QueueRun => ({
  id: "i1",
  attempt: 1,
  running: true,
  updated: NOW,
  started: NOW,
  step_limit: 60,
  route: "local",
  model: "Qwen3.6-35B (local)",
  tokens_per_second: 41.4,
  steps: [
    {
      step: 1,
      time: NOW,
      final: false,
      reason: "Look at the stub.",
      commands: [{ command: "sed -n 1,40p store.py", exit: 0, excerpt: "def create" }],
      approvals: [],
      exit_status: null,
      files: [],
    },
    {
      step: 2,
      time: NOW,
      final: false,
      reason: "Run the checks.",
      commands: [{ command: "pytest -q", exit: 1, excerpt: "KEY=[redacted aws_key]\n1 failed" }],
      approvals: [],
      exit_status: null,
      files: [],
    },
  ],
  ...overrides,
});

const section = (name: string) =>
  screen.getByRole("heading", { name }).closest("section") as HTMLElement;

const queueAnd = (runs: Record<string, () => unknown> = {}, over = {}) =>
  fakeServer({ "GET /api/v1/local-queue": () => overview(over), ...runs });
const RUN = { "GET /api/v1/local-queue/runs/i1/1": () => run() };
const link = (name: RegExp) => screen.getByRole("link", { name });

test("everything on the page opens what it shows, and nothing changes the queue", async () => {
  const sent = queueAnd(RUN);
  renderPage(<LocalAgents />, "/agents");
  expect(await screen.findByRole("heading", { name: "Jobs" })).toBeInTheDocument();
  const deck = screen.getByRole("region", { name: "Everything running now" });
  expect(await within(deck).findByText("tok/s right now")).toBeInTheDocument();
  expect(within(deck).getByRole("link", { name: "Open Create an idea" })).toHaveAttribute(
    "href",
    "/agents?job=i1",
  );
  // The working card: its job, who has it, who is next, and what the agent says.
  const card = screen.getByRole("article", { name: "Create an idea" });
  expect(within(card).getByRole("link", { name: /Create an idea/ })).toHaveAttribute(
    "href",
    "/agents?job=i1",
  );
  expect(within(card).getByRole("link", { name: /Bedrock/ })).toHaveAttribute(
    "href",
    "/personas/eng-0-bedrock",
  );
  expect(within(card).getByRole("link", { name: "Cloud reviewer" })).toHaveAttribute(
    "href",
    "/agents?show=review",
  );
  expect(within(card).getByText("Run the checks.")).toBeInTheDocument();
  expect(within(card).getByText("41 tok/s")).toBeInTheDocument();
  // The lists.
  const failed = within(section("Needs a look")).getByRole("link", { name: /Parse OFX/ });
  expect(failed).toHaveAttribute("href", "/agents?job=p2");
  expect(failed).toHaveTextContent("Ran out of steps before it finished · tried 2 times");
  expect(
    within(section("Just finished")).getByRole("link", { name: /List work items/ }),
  ).toHaveTextContent("In review");
  const next = within(section("Up next")).getByRole("link", { name: /List ideas/ });
  expect(next).toHaveAttribute("href", "/agents?job=i2");
  expect(next).toHaveTextContent("After “Create an idea”");
  expect(screen.queryByRole("button")).toBeNull();
  expect(sent.every((request) => request.method === "GET")).toBe(true);
});

test("each number opens the jobs behind it", async () => {
  queueAnd(RUN);
  renderPage(<LocalAgents />, "/agents");
  await screen.findByRole("heading", { name: "Jobs" });
  const tile = (name: string, list: string) =>
    expect(link(new RegExp(`^${name}$`))).toHaveAttribute("href", `/agents?show=${list}`);
  tile("1 Working", "working");
  tile("1 Waiting", "next");
  tile("1 In review", "review");
  tile("1 Failed", "failed");
  tile("4 Passed", "day");
  tile("80% Pass rate", "day");
  tile("30 min Per try", "day");
  // A job just started, 30 min, and one waiting at an 80% pass rate, two at a time.
  tile("~34 min Lined up", "next");
});

test("a list shows its jobs under the filters and searches them", async () => {
  queueAnd();
  renderPage(<LocalAgents />, "/agents?show=finished");
  expect(await screen.findByRole("heading", { name: "Finished" })).toBeInTheDocument();
  const filters = screen.getByRole("navigation", { name: "Which jobs" });
  expect(within(filters).getByRole("link", { name: "Finished 2" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  expect(screen.getByText("Create a work item")).toBeInTheDocument();
  fireEvent.change(screen.getByRole("searchbox"), { target: { value: "LIST" } });
  expect(screen.queryByText("Create a work item")).toBeNull();
  expect(screen.getByText("List work items")).toBeInTheDocument();
  fireEvent.change(screen.getByRole("searchbox"), { target: { value: "zzz" } });
  expect(screen.getByText("No job matches.")).toBeInTheDocument();
});

test("picking an hour on the chart opens that hour's jobs", async () => {
  const first = "2026-12-22T09:00:00+00:00";
  const second = "2026-12-22T10:00:00+00:00";
  queueAnd(RUN, {
    activity: [
      { hour: first, started: 1, finished: 2, failed: 1, ran: 3, minutes: 30 },
      { hour: second, started: 1, finished: 5, failed: 0, ran: 5, minutes: 50 },
    ],
  });
  renderPage(<LocalAgents />, "/agents");
  await screen.findByRole("heading", { name: "Jobs" });
  expect(link(/All 24 hours/)).toHaveAttribute("href", "/agents?show=day");
  fireEvent.change(screen.getByRole("slider", { name: "Hour" }), { target: { value: "0" } });
  const row = link(/2 passed, 1 failed/);
  expect(row).toHaveAttribute("href", `/agents?show=day&hour=${encodeURIComponent(first)}`);
  expect(screen.getByRole("slider")).toHaveAttribute(
    "aria-valuetext",
    expect.stringContaining("2 passed, 1 failed"),
  );
});

test("the deck says when no speed was reported instead of showing zero", async () => {
  queueAnd({ "GET /api/v1/local-queue/runs/i1/1": () => run({ tokens_per_second: null }) });
  renderPage(<LocalAgents />, "/agents");
  expect(await screen.findByText("speed not reported")).toBeInTheDocument();
  expect(screen.queryByText(/tok\/s/)).toBeNull();
});

test("a private job shows neither its title nor its steps", async () => {
  const secret = task({
    id: "f1",
    title: "Close the month",
    state: "running",
    data_class: "restricted",
    job: "draft",
    attempts: 1,
    started: NOW,
  });
  const sent = queueAnd({}, { tasks: [secret] });
  renderPage(<LocalAgents />, "/agents");
  expect(await screen.findByRole("article", { name: "Private job" })).toHaveTextContent(
    "Its steps stay on the Mac.",
  );
  expect(screen.queryByText(/Close the month/)).toBeNull();
  expect(sent.some((request) => request.path.includes("/runs/"))).toBe(false);
});

test("a waiting job opens to what it waits for and what waits on it", async () => {
  queueAnd(
    {},
    {
      tasks: [
        ...overview().tasks,
        task({ id: "i3", title: "Show ideas", depends_on: ["i2"], waiting: "waits for i2" }),
      ],
    },
  );
  renderPage(<LocalAgents />, "/agents?job=i2");
  const sheet = await screen.findByRole("dialog");
  expect(within(sheet).getByRole("link", { name: /Create an idea/ })).toHaveAttribute(
    "href",
    "/agents?job=i1",
  );
  expect(within(sheet).getByRole("link", { name: /Show ideas/ })).toBeInTheDocument();
});

test("closing a job opened from a full list returns to that list", async () => {
  queueAnd({}, { tasks: overview().tasks });
  renderPage(<LocalAgents />, "/agents?show=next");
  fireEvent.click(await screen.findByRole("link", { name: /List ideas/ }));
  fireEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Close" }));
  expect(screen.getByRole("navigation", { name: "Which jobs" })).toBeInTheDocument();
});

test("a private waiting job shows neither its id nor its title", async () => {
  const secret = task({ id: "rent-roll-fix", title: "Rent roll", data_class: "restricted" });
  queueAnd({}, { tasks: [secret] });
  renderPage(<LocalAgents />, "/agents?job=rent-roll-fix");
  expect(await screen.findByRole("dialog")).toHaveTextContent("2 tries at most");
  expect(document.body.textContent).not.toMatch(/rent/i);
});

test("a stale report is flagged", async () => {
  const old = new Date(Date.now() - 3 * 3600_000).toISOString();
  fakeServer({ "GET /api/v1/local-queue": () => overview({ stale: true, updated: old }) });
  renderPage(<LocalAgents />, "/agents");
  expect(await screen.findByText(/No news from the agents since 3 h ago/)).toBeInTheDocument();
});

test("with no report, the page says why instead of showing tasks", async () => {
  fakeServer({
    "GET /api/v1/local-queue": () =>
      overview({ available: false, problem: "The queue has not reported yet.", tasks: [] }),
  });
  renderPage(<LocalAgents />, "/agents");
  expect(await screen.findByText("The queue has not reported yet.")).toBeInTheDocument();
  expect(screen.queryByRole("heading", { name: "Working now" })).not.toBeInTheDocument();
});

test("words for times, states and waits", () => {
  const now = Date.parse("2026-12-10T19:00:00Z");
  expect(ago("2026-12-10T18:48:00Z", now)).toBe("12 min ago");
  expect(ago("2026-12-10T16:00:00Z", now)).toBe("3 h ago");
  expect(ago(null, now)).toBe("never");
  expect(roughly(0.2)).toBe("1 min");
  expect(roughly(89)).toBe("89 min");
  expect(roughly(420)).toBe("7 h");
  expect(titleOf(task({ title: "Add `x` to y" }))).toBe("Add x to y");
  expect(outcome(task({ state: "running", overdue: true })).label).toBe("Taking long");
  expect(outcome(task({ state: "review" })).label).toBe("In review");
  expect(outcome(task({ state: "review", job: "draft" })).label).toBe("Ready to read");
  expect(whyFailed(task({ note: "checks failed", attempts: 1 }))).toBe("Checks failed");
  expect(whyFailed(task({ note: "rent roll", data_class: "restricted" }))).toBe(
    "It stopped without saying why",
  );
  expect(waitsFor(task({}), [])).toBe("Next in line");
  expect(waitsFor(task({ waiting: "gate" }), [])).toBe("On hold");
});

test("two build jobs never share an agent, and a named worker keeps its job", () => {
  const job = (id: string, over: Partial<QueueTask> = {}) =>
    task({ id, state: "running", started: `2026-12-22T1${id}:00:00Z`, ...over });
  const names = (...tasks: QueueTask[]) =>
    Object.fromEntries([...crew(tasks)].map(([id, agent]) => [id, agent.name]));
  // No worker named: the job that started first is Bedrock's, whatever the order of the list.
  expect(names(job("2"), job("1"))).toEqual({ 1: "Bedrock", 2: "Mantle" });
  // The second worker is Mantle even once it works alone.
  expect(names(job("2", { worker: 2 }))).toEqual({ 2: "Mantle" });
  expect(names(job("1", { worker: 2 }), job("2", { worker: 1 }))).toEqual({
    1: "Mantle",
    2: "Bedrock",
  });
  // A job without a worker takes the agent that is left, and so does one naming a taken worker.
  expect(names(job("1"), job("2", { worker: 1 }))).toEqual({ 1: "Mantle", 2: "Bedrock" });
  expect(names(job("1", { worker: 2 }), job("2", { worker: 2 }))).toEqual({
    1: "Mantle",
    2: "Bedrock",
  });
  expect(names(job("1", { job: "draft" }), job("2"))).toEqual({ 1: "Atlas", 2: "Bedrock" });
  expect(names(task({}))).toEqual({});
  // Eight at once: eight agents, whether or not the queue names the workers.
  const all = ["Bedrock", "Mantle", "Basalt", "Magma", "Core", "Flint", "Geode", "Quartz"];
  const crowd = (over: (id: number) => Partial<QueueTask>) =>
    names(...all.map((_, index) => job(String(index + 1), over(index + 1))));
  const expected = Object.fromEntries(all.map((name, index) => [index + 1, name]));
  expect(crowd(() => ({}))).toEqual(expected);
  expect(crowd((worker) => ({ worker }))).toEqual(expected);
  // Past the named agents each worker still has its own, named by its number.
  const ten = Array.from({ length: 10 }, (_, index) => job(`${10 + index}`));
  expect(names(...ten)).toMatchObject({ 17: "Quartz", 18: "Builder 9", 19: "Builder 10" });
  expect(names(job("1", { worker: 12 }), job("2", { worker: 12 }))).toEqual({
    1: "Builder 12",
    2: "Bedrock",
  });
});

test("the deck shows each agent once: at work on its job, or asleep", async () => {
  const more = task({ id: "i9", title: "Another", state: "running", attempts: 1, started: NOW });
  queueAnd(
    { ...RUN, "GET /api/v1/local-queue/runs/i9/1": () => run({ id: "i9" }) },
    { tasks: [...overview().tasks, more, task({ id: "w1" }), task({ id: "w2" })] },
  );
  renderPage(<LocalAgents />, "/agents");
  const deck = await screen.findByRole("region", { name: "Everything running now" });
  const faces = within(deck)
    .getAllByRole("img")
    .map((face) => face.getAttribute("aria-label"));
  expect(faces).toEqual(["Bedrock, writing", "Mantle, writing", "Atlas, idle"]);
  expect(within(deck).getByRole("link", { name: "Open Atlas" })).toHaveAttribute(
    "href",
    "/personas/po-1-atlas",
  );
});

test("the deck shows a builder asleep only when its worker is switched on", async () => {
  queueAnd(RUN, { workers: 4 });
  renderPage(<LocalAgents />, "/agents");
  const deck = await screen.findByRole("region", { name: "Everything running now" });
  const faces = within(deck)
    .getAllByRole("img")
    .map((face) => face.getAttribute("aria-label"));
  expect(faces).toEqual([
    "Bedrock, writing",
    "Mantle, idle",
    "Basalt, idle",
    "Magma, idle",
    "Atlas, idle",
  ]);
});

test("past four working jobs, Jobs lists them as rows that open the job", async () => {
  const many = (count: number) =>
    Array.from({ length: count }, (_, index) =>
      task({
        id: `m${index + 1}`,
        title: `Job ${index + 1}`,
        state: "running",
        attempts: 1,
        started: NOW,
        worker: index + 1,
      }),
    );
  const runs = Object.fromEntries(
    many(5).map(({ id }) => [`GET /api/v1/local-queue/runs/${id}/1`, () => run({ id })]),
  );
  queueAnd(runs, { workers: 5, tasks: many(4) });
  const { unmount } = renderPage(<LocalAgents />, "/agents");
  expect(await screen.findAllByRole("article")).toHaveLength(4);
  unmount();
  queueAnd(runs, { workers: 5, tasks: many(5) });
  renderPage(<LocalAgents />, "/agents");
  expect(await screen.findByRole("link", { name: /Core · Job 5/ })).toHaveAttribute(
    "href",
    "/agents?job=m5",
  );
  expect(screen.queryByRole("article")).toBeNull();
  const deck = screen.getByRole("region", { name: "Everything running now" });
  const places = [...deck.querySelectorAll<HTMLElement>(".live-node")].map(
    ({ style }) => `${style.left} ${style.top}`,
  );
  expect(new Set(places).size).toBe(6);
});

test("a deck of twelve builders gives each its own seat, page and face", async () => {
  const building = task({ id: "z", state: "running", attempts: 1, started: NOW, worker: 11 });
  queueAnd(
    { "GET /api/v1/local-queue/runs/z/1": () => run({ id: "z" }) },
    { workers: 12, tasks: [building] },
  );
  renderPage(<LocalAgents />, "/agents");
  const deck = await screen.findByRole("region", { name: "Everything running now" });
  const faces = within(deck).getAllByRole("img");
  expect(faces.map((face) => face.getAttribute("aria-label"))).toContain("Builder 11, writing");
  const nodes = [...deck.querySelectorAll<HTMLElement>(".live-node")];
  expect(nodes).toHaveLength(13);
  expect(new Set(nodes.map(({ style }) => `${style.left} ${style.top}`)).size).toBe(13);
  const pages = within(deck).getAllByRole("link");
  expect(new Set(pages.map((page) => page.getAttribute("href"))).size).toBe(13);
});

test("the time left counts every worker", () => {
  const tasks = [task({ id: "a" }), task({ id: "b" })];
  const queue = (workers: number) =>
    overview({
      workers,
      tasks,
      activity: [{ hour: NOW, started: 1, finished: 1, failed: 0, ran: 1, minutes: 60 }],
    });
  expect(pace(queue(2)).left).toBe(60);
  expect(pace(queue(4)).left).toBe(30);
});

test("a job waits for what the queue waits for: not a job in review, nor a replaced one", () => {
  const waiting = task({ id: "b", depends_on: ["a"], waiting: "waits for a2 (pending)" });
  const before = (over: Partial<QueueTask>) => task({ id: "a", title: "Parent", ...over });
  const split = before({ state: "superseded", replaced_by: ["a1", "a2"] });
  const parts = [task({ id: "a1", state: "done" }), task({ id: "a2", title: "Part two" })];
  expect(waitsFor(waiting, [split, ...parts])).toBe("After “Part two”");
  expect(waitsFor(waiting, [before({ state: "running" })])).toBe("After “Parent”");
  // In review it holds nothing up, so something else does.
  expect(waitsFor(waiting, [before({ state: "review" })])).toBe("On hold");
  expect(waitsFor({ ...waiting, waiting: null }, [before({ state: "review" })])).toBe(
    "Next in line",
  );
  // Replacements that lead back to each other end the search.
  const loop = [before({ state: "superseded", replaced_by: ["a"] })];
  expect(waitsFor(waiting, loop)).toBe("On hold");
});

test("a job starts by itself unless a gate, a failure or an unknown job holds it", () => {
  const job = task({ id: "b", depends_on: ["a"], waiting: "waits for a" });
  const starts = (over: Partial<QueueTask>) =>
    startsByItself(job, [job, task({ id: "a", ...over })]);
  expect(startsByItself(task({}), [])).toBe(true);
  expect(startsByItself(task({ waiting: "backing off until 10:00" }), [])).toBe(true);
  expect(startsByItself(task({ waiting: "gated on phase2" }), [])).toBe(false);
  expect(starts({ state: "running" })).toBe(true);
  expect(starts({})).toBe(true);
  expect(starts({ waiting: "gated on phase2" })).toBe(false);
  expect(starts({ state: "blocked" })).toBe(false);
  expect(starts({ depends_on: ["b"], waiting: "waits for b" })).toBe(false);
  expect(startsByItself(job, [job])).toBe(false);
});

test("time left counts running jobs and those that start by themselves", () => {
  const now = Date.parse(NOW);
  const left = (tasks: QueueTask[]) =>
    pace(overview({ tasks: [...overview().tasks.filter((t) => t.id === "p2"), ...tasks] }), now)
      .left;
  const gated = task({ id: "g", waiting: "gated on phase2" });
  const started = (minutes: number) => new Date(now - minutes * 60_000).toISOString();
  expect(left([gated])).toBe(0);
  expect(left([gated, task({ id: "r" })])).toBeCloseTo(30 / 0.8 / 2);
  expect(left([task({ state: "running", started: started(20) })])).toBeCloseTo(10 / 2);
  expect(left([task({ state: "running", started: started(50) })])).toBe(0);
});

test("the pace is unknown, not zero, when nothing ended in the last day", () => {
  const quiet = overview({ activity: [], tasks: [task({})] });
  expect(pace(quiet)).toEqual({ passed: 0, share: null, average: null, left: null });
  expect(pace({ ...quiet, tasks: [] }).left).toBe(0);
});

test("an hour's jobs are those whose last try ended in it, the end left out", () => {
  const hour = "2026-12-22T10:00:00+00:00";
  const at = (id: string, time: string) =>
    task({
      id,
      state: "done",
      last_attempt: { ok: true, exit_status: "Submitted", steps: 1, minutes: 1, note: "", time },
    });
  const tasks = [
    at("before", "2026-12-22T09:59:59Z"),
    at("start", "2026-12-22T10:00:00Z"),
    at("late", "2026-12-22T10:59:59Z"),
    at("after", "2026-12-22T11:00:00Z"),
  ];
  const from = "2026-12-22T09:00:00+00:00";
  const activity = [{ hour: from, started: 0, finished: 4, failed: 0, ran: 4, minutes: 4 }];
  const view = overview({ tasks, activity });
  expect(jobsFor("day", view, hour).map((each) => each.id)).toEqual(["late", "start"]);
  expect(jobsFor("day", view)).toHaveLength(4);
});

test("a finished job's timeline lists the files it changed", async () => {
  const done = run({
    running: false,
    steps: [
      ...run().steps,
      {
        step: 3,
        time: NOW,
        final: true,
        reason: "",
        commands: [],
        approvals: [],
        exit_status: "Submitted",
        files: [{ path: "src/store.py", added: 18, removed: 2 }],
      },
    ],
  });
  fakeServer({
    "GET /api/v1/local-queue": () =>
      overview({
        tasks: [task({ id: "i1", title: "Create an idea", state: "review", attempts: 1 })],
      }),
    "GET /api/v1/local-queue/runs/i1/1": () => done,
  });
  renderPage(<LocalAgents />, "/agents?job=i1");
  const sheet = await screen.findByRole("dialog");
  expect(await within(sheet).findByText("store.py")).toBeInTheDocument();
  expect(within(sheet).getByText("+18 −2")).toBeInTheDocument();
  expect(within(sheet).getByText("In review")).toBeInTheDocument();
});

test("a restricted job's timeline is not fetched and says it is not built", async () => {
  const sent = fakeServer({
    "GET /api/v1/local-queue": () =>
      overview({
        tasks: [
          task({
            id: "f1",
            title: "Close the month",
            state: "review",
            attempts: 1,
            data_class: "restricted",
          }),
        ],
      }),
  });
  renderPage(<LocalAgents />, "/agents?job=f1");
  const sheet = await screen.findByRole("dialog");
  expect(within(sheet).getByText(/restricted job.*not built yet/s)).toBeInTheDocument();
  expect(sent.some((r) => r.path.includes("/runs/"))).toBe(false);
});

test("an attempt without a timeline says so", async () => {
  fakeServer({
    "GET /api/v1/local-queue": () =>
      overview({
        tasks: [task({ id: "i1", title: "Create an idea", state: "blocked", attempts: 2 })],
      }),
  });
  renderPage(<LocalAgents />, "/agents?job=i1");
  const sheet = await screen.findByRole("dialog");
  expect(await within(sheet).findByText(/No timeline for this attempt/)).toBeInTheDocument();
});

test("a multi-line command shows its first line and a count; the model drops its publisher", () => {
  expect(commandLine("cat <<'EOF' > a.py\nx = 1\nEOF")).toBe("cat <<'EOF' > a.py … (2 more lines)");
  expect(commandLine("pytest -q")).toBe("pytest -q");
  expect(routeLine({ route: "local", model: "mlx-community/Qwen3-4bit" } as QueueRun)).toBe(
    "Local · Qwen3-4bit",
  );
});

test("New work and the requests show only while the idea chat is open", async () => {
  const answers = (status: string) => ({
    "GET /api/v1/local-queue": () => overview(),
    "GET /api/v1/build": () => ({
      live: true,
      areas: [{ path: "/idea-chats", name: "Idea chat", phase: "", note: "", status }],
    }),
    "GET /api/v1/idea-chats": () => ({
      ideas: [{ id: "idea-1", title: "Plants", state: "asking" }],
    }),
    "GET /api/v1/requests": () => ({ available: false, problem: "None yet.", requests: [] }),
  });
  fakeServer(answers("built"));
  const view = renderPage(<LocalAgents />, "/agents");
  expect(await screen.findByRole("link", { name: "New work" })).toHaveAttribute(
    "href",
    "/idea-chats",
  );
  expect(await screen.findByRole("link", { name: /Plants/ })).toHaveAttribute(
    "href",
    "/idea-chats/idea-1",
  );
  view.unmount();
  const sent = fakeServer(answers("not_built"));
  renderPage(<LocalAgents />, "/agents");
  await screen.findByRole("heading", { level: 1, name: "Jobs" });
  await waitFor(() => expect(sent.some((one) => one.path === "/api/v1/build")).toBe(true));
  expect(screen.queryByRole("link", { name: "New work" })).not.toBeInTheDocument();
  expect(sent.some((one) => one.path === "/api/v1/idea-chats")).toBe(false);
});

test("a job put on hold by hand waits, and is not one that failed", async () => {
  const stopped = { state: "blocked", attempts: 1 } as const;
  const held = task({ id: "h", title: "Held job", held: true, depends_on: ["f"], ...stopped });
  const tasks = [held, task({ id: "f", title: "Broken job", ...stopped }), task({ id: "n" })];
  const queue = overview({ tasks });
  expect(jobsFor("failed", queue).map(({ id }) => id)).toEqual(["f"]);
  expect(jobsFor("next", queue).map(({ id }) => id)).toEqual(["n", "h"]);
  expect(outcome(held).label).toBe("On hold");
  expect(waitsFor(held, tasks)).toBe("On hold");
  queueAnd({}, { tasks });
  renderPage(<LocalAgents />, "/agents");
  expect(await screen.findByRole("link", { name: "1 Failed" })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "2 Waiting" })).toBeInTheDocument();
});

test("a finished list that was cut says how many there are", async () => {
  queueAnd({}, { finished_total: 869 });
  renderPage(<LocalAgents />, "/agents?show=finished");
  expect(await screen.findByRole("link", { name: "Finished 869" })).toBeInTheDocument();
  expect(screen.getByText(/The newest 2 of 869\./)).toBeInTheDocument();
});

test("workers_pinned true with reason pinned shows Manual with agent slots", async () => {
  queueAnd({}, { workers: 4, workers_pinned: true, workers_reason: "pinned", workers_since: NOW });
  renderPage(<LocalAgents />, "/agents");
  expect(await screen.findByRole("heading", { name: "Jobs" })).toBeInTheDocument();
  expect(screen.getByText(/4 agent slots · Manual/)).toBeInTheDocument();
});

test("workers_reason override with pinned shows Command line with agent slot", async () => {
  queueAnd({}, { workers: 1, workers_pinned: true, workers_reason: "override" });
  renderPage(<LocalAgents />, "/agents");
  expect(await screen.findByRole("heading", { name: "Jobs" })).toBeInTheDocument();
  expect(screen.getByText(/1 agent slot · Command line/)).toBeInTheDocument();
});

test("default pinned false shows Default with agent slots", async () => {
  queueAnd({}, { workers: 2, workers_pinned: false, workers_reason: "default" });
  renderPage(<LocalAgents />, "/agents");
  expect(await screen.findByRole("heading", { name: "Jobs" })).toBeInTheDocument();
  expect(screen.getByText(/2 agent slots · Default/)).toBeInTheDocument();
});

test("legacy reports without reason do not claim the current setting", async () => {
  queueAnd({}, { workers: 4 });
  renderPage(<LocalAgents />, "/agents");
  expect(await screen.findByRole("heading", { name: "Jobs" })).toBeInTheDocument();
  expect(screen.queryByText(/4 agent slots · Manual/)).not.toBeInTheDocument();
});

test("a fresh report with yesterday workers_since still shows observed", async () => {
  const yesterday = new Date(Date.now() - 86400_000).toISOString();
  queueAnd(
    {},
    { workers: 4, workers_pinned: true, workers_reason: "pinned", workers_since: yesterday },
  );
  renderPage(<LocalAgents />, "/agents");
  expect(await screen.findByRole("heading", { name: "Jobs" })).toBeInTheDocument();
  expect(screen.getByText(/4 agent slots · Manual · observed/)).toBeInTheDocument();
});

test("stale reports do not claim the current setting", async () => {
  queueAnd({}, { stale: true, workers: 4, workers_pinned: true, workers_reason: "pinned" });
  renderPage(<LocalAgents />, "/agents");
  expect(await screen.findByRole("heading", { name: "Jobs" })).toBeInTheDocument();
  expect(screen.queryByText(/4 agent slots · Manual/)).not.toBeInTheDocument();
});

test("unknown reason PRIVATE SENTINEL does not claim the current setting", async () => {
  queueAnd({}, { workers: 4, workers_pinned: true, workers_reason: "PRIVATE SENTINEL" });
  renderPage(<LocalAgents />, "/agents");
  expect(await screen.findByRole("heading", { name: "Jobs" })).toBeInTheDocument();
  expect(screen.queryByText(/4 agent slots · Manual/)).not.toBeInTheDocument();
  expect(screen.queryByText("PRIVATE SENTINEL")).not.toBeInTheDocument();
  expect(document.body.textContent).not.toContain("PRIVATE SENTINEL");
});

test.each([
  {
    label: "initial load while the very first hardware reading is pending",
    data: undefined,
    error: null,
    isLoading: true,
  },
  {
    label: "failed refresh",
    data: { hardware: null },
    error: new Error("refresh failed"),
    isLoading: false,
  },
])("useSystem with $label", async ({ data, error, isLoading }) => {
  const openSpy = vi
    .spyOn(gates, "useOpen")
    .mockImplementation((path: string) => path === "/system");
  const systemSpy = vi.spyOn(queries, "useSystem").mockReturnValue({
    data,
    error,
    isLoading,
  } as unknown as ReturnType<typeof queries.useSystem>);
  try {
    queueAnd();
    renderPage(<LocalAgents />, "/agents");
    await waitFor(() => {
      expect(systemSpy).toHaveBeenCalled();
    });
    expect(screen.queryByText("Hardware readings unavailable")).not.toBeInTheDocument();
    expect(screen.queryByText("System details")).not.toBeInTheDocument();
    expect(screen.queryByText("refresh failed")).not.toBeInTheDocument();
  } finally {
    openSpy.mockRestore();
    systemSpy.mockRestore();
  }
});
test("useSystem with hardware null shows unavailable text and System details link", async () => {
  const openSpy = vi
    .spyOn(gates, "useOpen")
    .mockImplementation((path: string) => path === "/system");
  const systemSpy = vi.spyOn(queries, "useSystem").mockReturnValue({
    data: { hardware: null },
    error: null,
    isLoading: false,
  } as ReturnType<typeof queries.useSystem>);
  try {
    queueAnd();
    renderPage(<LocalAgents />, "/agents");
    await waitFor(() => {
      expect(systemSpy).toHaveBeenCalled();
    });
    expect(screen.getByText("Hardware readings unavailable")).toBeInTheDocument();
    const link = screen.getByRole("link", { name: /System details/ });
    expect(link).toHaveAttribute("href", "/system");
  } finally {
    openSpy.mockRestore();
    systemSpy.mockRestore();
  }
});
