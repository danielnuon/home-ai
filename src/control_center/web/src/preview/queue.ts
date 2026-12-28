/**
 * @file The job queue in the preview: a handful of made-up jobs in every state, so the preview and
 * its layout and accessibility checks cover Jobs and Today's Live widget. The installed Brain reads
 * the real queue's export (decision 230) and never shows these.
 */
import type { LocalQueueOverview, QueueRun, QueueRunStep, QueueTask } from "../api/types";
import { notFound } from "./errors";

const ago = (minutes: number) => new Date(Date.now() - minutes * 60_000).toISOString();

const job = (id: string, title: string, over: Partial<QueueTask> = {}): QueueTask => ({
  id,
  title,
  state: "pending",
  data_class: "internal",
  job: "draft",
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
  updated: ago(5),
  worker: null,
  overdue: false,
  last_attempt: null,
  ...over,
});

const ended = (minutes: number, took: number, exit = "Submitted"): Partial<QueueTask> => ({
  attempts: exit === "Submitted" ? 1 : 2,
  updated: ago(minutes),
  last_attempt: {
    ok: exit === "Submitted",
    exit_status: exit,
    steps: 12,
    minutes: took,
    note: "",
    time: ago(minutes),
  },
});

const working = (minutes: number): Partial<QueueTask> => ({
  state: "running",
  attempts: 1,
  started: ago(minutes),
});

const jobs = (): QueueTask[] => [
  job("garden-1", "Garden app: remember the last watering", {
    ...working(10),
    job: "code",
    worker: 1,
  }),
  job("garden-2", "Garden app: sort the beds by name", { ...working(4), job: "code", worker: 2 }),
  job("garden-3", "Garden app: show the next frost", { ...working(17), job: "code", worker: 3 }),
  job("garden-4", "Garden app: print a planting list", { ...working(2), job: "code", worker: 4 }),
  job("garden-5", "Garden app: warn before a dry spell", { ...working(8), job: "code", worker: 5 }),
  job("garden-6", "Garden app: list seeds by month", { ...working(6), job: "code", worker: 6 }),
  job("garden-7", "Garden app: export the plan", { ...working(3), job: "code", worker: 7 }),
  job("garden-8", "Garden app: undo a deleted bed", { ...working(1), job: "code", worker: 8 }),
  job("plants-1", "Compare three raised-bed kits"),
  job("notes-9", "Sort last month's notes", {
    state: "blocked",
    ...ended(45, 30, "LimitsExceeded"),
  }),
  job("plan-3", "Draft the weekly plan", { state: "review", ...ended(18, 6) }),
  job("garden-0", "Garden app: list the beds", {
    state: "review",
    job: "code",
    branch: "local/garden-0",
    ...ended(70, 12),
  }),
  job("notes-8", "Sort new notes into areas", { state: "done", ...ended(130, 4) }),
  job("plants-2", "Write up the raised-bed choice", {
    depends_on: ["plants-1"],
    waiting: "waits for plants-1 (pending)",
  }),
  job("reading-1", "Summarize this week's reading list"),
];

/** Jobs that ended in each of the last 24 hours: made up, but steady from one load to the next. */
const activity = () =>
  Array.from({ length: 24 }, (_, index) => ({
    hour: ago((23 - index) * 60),
    started: index % 4,
    finished: (index * 7) % 5,
    failed: index % 6 === 0 ? 1 : 0,
    ran: 1 + (index % 3),
    minutes: 12 * (1 + (index % 3)),
  }));

/** The queue as its export reads. */
export function localQueue(): LocalQueueOverview {
  const tasks = jobs();
  const counts: Record<string, number> = {};
  for (const task of tasks) counts[task.state] = (counts[task.state] ?? 0) + 1;
  return {
    available: true,
    problem: null,
    updated: ago(0),
    stale: false,
    counts,
    tasks,
    finished_total: (counts.review ?? 0) + (counts.done ?? 0),
    build_counts: null,
    events: [],
    workers: 8,
    workers_pinned: null,
    workers_reason: null,
    workers_since: null,
    activity: activity(),
    reviews: [],
  };
}

const step = (n: number, reason: string, command: string, exit = 0): QueueRunStep => ({
  step: n,
  time: ago(8 - n),
  final: false,
  reason,
  commands: [{ command, exit, excerpt: exit ? "1 failed" : "ok" }],
  approvals: [],
  exit_status: null,
  files: [],
});

/** One job's timeline; a job that has not run has none. */
export function localQueueRun(id: string, attempt: number): QueueRun {
  const task = jobs().find((each) => each.id === id);
  if (!task || task.attempts !== attempt) throw notFound("No timeline for this attempt.");
  const running = task.state === "running";
  return {
    id,
    attempt,
    running,
    updated: ago(0),
    started: task.started ?? ago(60),
    step_limit: 60,
    route: "local",
    model: "sample-model",
    tokens_per_second: running ? 38 : null,
    steps: [
      step(1, "I'll read the task and the files it names first.", "cat task.md"),
      step(2, "One check fails, so I'll look at what it expects.", "pytest -q", 1),
      step(3, "The date was never saved. I'll store it, then run the checks again.", "pytest -q"),
    ],
  };
}
