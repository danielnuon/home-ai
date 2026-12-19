/**
 * @file Local agents: each task under its state, failures with their attempts, Claude's review
 * lists, a stale report flagged, and no control that changes the queue (decision 230).
 */
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import type { LocalQueueOverview, QueueRun, QueueTask } from "../api/types";
import { fakeServer, renderPage } from "../test/render";
import { commandLine, routeLine } from "./agents/Timeline";
import { clock } from "./agents/Visuals";
import LocalAgents, { ago, countLine, jobLabel, taskMeta, taskStatus } from "./LocalAgents";

const NOW = new Date().toISOString();

const task = (overrides: Partial<QueueTask>): QueueTask => ({
  id: "t1",
  title: "A task",
  state: "pending",
  data_class: "public",
  job: "code",
  persona: null,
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
    task({ id: "i2", title: "List ideas", waiting: "waits for i1 (running)" }),
    task({ id: "wi1", title: "Create a work item", state: "done" }),
    task({
      id: "p1",
      title: "Parse bank CSVs",
      state: "superseded",
      attempts: 2,
      replaced_by: ["p1a", "p1b"],
    }),
  ],
  events: [{ time: NOW, task: "i1", event: "claimed", note: "attempt 1" }],
  activity: [
    { hour: NOW, started: 2, finished: 3, failed: 1 },
    { hour: new Date(Date.now() - 3600_000).toISOString(), started: 1, finished: 1, failed: 0 },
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

test("each task shows under its state, with what it waits on and how it failed", async () => {
  const sent = fakeServer({
    "GET /api/v1/local-queue": () => overview(),
    "GET /api/v1/local-queue/runs/i1/1": () => run(),
  });
  renderPage(<LocalAgents />, "/agents");
  expect(await screen.findByRole("heading", { name: "Jobs" })).toBeInTheDocument();
  const working = section("Now running");
  expect(within(working).getByText("Create an idea")).toBeInTheDocument();
  expect(within(working).getByRole("timer")).toHaveTextContent(/^\d\d:\d\d$/);
  // Tiles, the state bar's legend and the 24-hour chart carry their numbers in words.
  expect(screen.getByText("4 finished in 24 h")).toBeInTheDocument();
  expect(screen.getByText("Failed · 1")).toBeInTheDocument();
  expect(screen.getByText("Split · 1")).toBeInTheDocument();
  expect(within(section("Last 24 hours")).getByText("Failed attempts · 1")).toBeInTheDocument();
  expect(within(section("Ready for Claude's review")).getByText(/local\/wi2/)).toBeInTheDocument();
  const failed = section("Failed");
  expect(within(failed).getByText(/LimitsExceeded/)).toBeInTheDocument();
  expect(within(failed).getByText(/tried 2 of 2/)).toBeInTheDocument();
  expect(within(section("Queued")).getByText(/waits for i1 \(running\)/)).toBeInTheDocument();
  expect(screen.getByText(/# Phase 11/)).toBeInTheDocument();
  expect(screen.getByText("1 merged or cancelled")).toBeInTheDocument();
  // A split task leaves Failed and names what replaced it.
  expect(within(failed).queryByText("Parse bank CSVs")).not.toBeInTheDocument();
  expect(
    within(section("Split into smaller tasks")).getByText(/split into p1a, p1b/),
  ).toBeInTheDocument();
  // Read-only: the only buttons open a running job's timeline, and nothing but GETs were sent.
  const buttons = screen.getAllByRole("button");
  expect(buttons).toHaveLength(1);
  expect(buttons[0]).toHaveAccessibleName(/Create an idea.*Open its timeline/);
  expect(sent.every((r) => r.method === "GET")).toBe(true);
});

test("a stale report is flagged", async () => {
  const old = new Date(Date.now() - 3 * 3600_000).toISOString();
  fakeServer({ "GET /api/v1/local-queue": () => overview({ stale: true, updated: old }) });
  renderPage(<LocalAgents />, "/agents");
  expect(await screen.findByText(/has not reported since 3 h ago/)).toBeInTheDocument();
});

test("with no report, the page says why instead of showing tasks", async () => {
  fakeServer({
    "GET /api/v1/local-queue": () =>
      overview({ available: false, problem: "The queue has not reported yet.", tasks: [] }),
  });
  renderPage(<LocalAgents />, "/agents");
  expect(await screen.findByText("The queue has not reported yet.")).toBeInTheDocument();
  expect(screen.queryByRole("heading", { name: "Now running" })).not.toBeInTheDocument();
});

test("the run clock counts minutes and hours", () => {
  const start = "2026-12-10T19:00:00Z";
  expect(clock(start, Date.parse("2026-12-10T19:12:05Z"))).toBe("12:05");
  expect(clock(start, Date.parse("2026-12-10T21:03:09Z"))).toBe("2:03:09");
  expect(clock(start, Date.parse("2026-12-10T18:00:00Z"))).toBe("00:00");
});

test("words for times, counts and states", () => {
  const now = Date.parse("2026-12-10T19:00:00Z");
  expect(ago("2026-12-10T18:48:00Z", now)).toBe("12 min ago");
  expect(ago("2026-12-10T16:00:00Z", now)).toBe("3 h ago");
  expect(ago(null, now)).toBe("never");
  expect(countLine({ running: 2, pending: 31, blocked: 7 })).toBe(
    "2 running · 31 queued · 7 failed",
  );
  expect(countLine({})).toBe("No tasks");
  expect(taskStatus(task({ state: "running", overdue: true })).label).toBe("Running long");
  expect(taskMeta(task({ attempts: 1, waiting: null }))).toBe(
    "t1 · next in line · attempt 1 of 2 failed",
  );

  // jobLabel tests
  expect(jobLabel(task({ job: "code", persona: null }))).toBe("");
  expect(taskMeta(task({ job: "code", persona: null, attempts: 1, waiting: null }))).toBe(
    "t1 · next in line · attempt 1 of 2 failed",
  );
  expect(jobLabel(task({ job: "draft", persona: null }))).toBe("Draft");
  expect(jobLabel(task({ job: "code", persona: "eng-1-bolt" }))).toBe("as eng-1-bolt");
  expect(taskMeta(task({ job: "triage", persona: "x", attempts: 1, waiting: null }))).toBe(
    "Triage · as x · t1 · next in line · attempt 1 of 2 failed",
  );
});

test("a running job shows its step, route and latest commands, and opens its timeline", async () => {
  const sent = fakeServer({
    "GET /api/v1/local-queue": () => overview(),
    "GET /api/v1/local-queue/runs/i1/1": () => run(),
  });
  renderPage(<LocalAgents />, "/agents");
  await screen.findByRole("heading", { name: "Now running" });
  const now = section("Now running");
  expect(
    await within(now).findByText("Step 2 of 60 · Local · Qwen3.6-35B (local)"),
  ).toBeInTheDocument();
  expect(within(now).getByText("pytest -q")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: /Create an idea.*Open its timeline/ }));
  const sheet = await screen.findByRole("dialog");
  expect(within(sheet).getByText("Run the checks.")).toBeInTheDocument();
  expect(within(sheet).getByText("exit 1")).toBeInTheDocument();
  expect(within(sheet).getByText(/\[redacted aws_key\]/)).toBeInTheDocument();
  expect(sent.every((r) => r.method === "GET")).toBe(true);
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
  expect(await within(sheet).findByText("src/store.py")).toBeInTheDocument();
  expect(within(sheet).getByText("+18 −2")).toBeInTheDocument();
  expect(within(sheet).getByText(/Finished · Submitted/)).toBeInTheDocument();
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
