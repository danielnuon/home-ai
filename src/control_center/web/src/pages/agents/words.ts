/**
 * @file The words Jobs uses for a job (decision 257): its title without code marks, how it ended,
 * what it waits for and why it failed, in plain words, and which jobs belong in each list. Pure
 * functions, shared by the Jobs page and Today's Live widget.
 */
import type { QueueRun, QueueTask, StatusLabel } from "../../api/types";
import type { FaceGroup } from "../../components/antennas";

/** Only these classes have their title and steps shown; any other job stays private. */
export const SHOWN = new Set<QueueTask["data_class"]>(["public", "internal"]);

/** Where a job's timeline opens. */
export const jobLink = (task: { id: string }) => `/agents?job=${encodeURIComponent(task.id)}`;

/** The same from inside the Jobs page: keeps the list it is on, so closing returns to that list. */
export function jobLinkFrom(params: URLSearchParams, task: { id: string }): string {
  const to = new URLSearchParams(params);
  to.set("job", task.id);
  return `/agents?${to}`;
}

/** "just now", "12 min ago", "3 h ago" or "2 d ago". */
export function ago(at: string | null, now = Date.now()): string {
  if (!at) return "never";
  const minutes = Math.round((now - Date.parse(at)) / 60_000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  if (minutes < 48 * 60) return `${Math.round(minutes / 60)} h ago`;
  return `${Math.round(minutes / 1440)} d ago`;
}

/** The title without code marks, or "Private job" for a job whose content stays on the Mac. */
export function titleOf(task: QueueTask): string {
  return SHOWN.has(task.data_class) ? task.title.replaceAll("`", "") : "Private job";
}

/** What the agent last said it was doing, or "" before its first words. */
export function latestReason(run: QueueRun): string {
  const spoken = run.steps.filter((step) => !step.final && step.reason.trim());
  return spoken.at(-1)?.reason.trim() ?? "";
}

const OUTCOMES: Record<QueueTask["state"], StatusLabel> = {
  running: { status: "in_progress", label: "Working" },
  pending: { status: "neutral", label: "Waiting" },
  review: { status: "in_progress", label: "In review" },
  done: { status: "healthy", label: "Done" },
  blocked: { status: "problem", label: "Failed" },
  cancelled: { status: "neutral", label: "Cancelled" },
  superseded: { status: "neutral", label: "Replaced" },
};

/** Whether a job stopped by itself and needs a look; one put on hold by hand did not fail. */
export const hasFailed = (task: QueueTask) => task.state === "blocked" && !task.held;

/** How a job stands. A finished note is ready to read; finished code waits for its review. */
export function outcome(task: QueueTask): StatusLabel {
  if (task.state === "running" && task.overdue) {
    return { status: "attention", label: "Taking long" };
  }
  if (task.state === "review" && task.job !== "code") {
    return { status: "healthy", label: "Ready to read" };
  }
  if (task.state === "blocked" && task.held) return { status: "neutral", label: "On hold" };
  return OUTCOMES[task.state];
}

const EXIT_WORDS: Record<string, string> = {
  LimitsExceeded: "Ran out of steps before it finished",
  TimeExceeded: "Ran out of time before it finished",
};

/** Why a failed job stopped, in a sentence; a private job's own note stays on the Mac. */
export function whyFailed(task: QueueTask): string {
  const known = EXIT_WORDS[task.last_attempt?.exit_status ?? ""];
  const note = SHOWN.has(task.data_class) ? task.note : "";
  const why = known ?? (note || "It stopped without saying why");
  const tries = task.attempts > 1 ? ` · tried ${task.attempts} times` : "";
  return `${why.charAt(0).toUpperCase()}${why.slice(1)}${tries}`;
}

/** The ids a job depends on, with a replaced job's id swapped for its replacements' ids. */
function dependencies(task: QueueTask, tasks: QueueTask[]): string[] {
  const seen = new Set<string>();
  const found: string[] = [];
  const todo = [...task.depends_on];
  for (let id = todo.shift(); id !== undefined; id = todo.shift()) {
    if (seen.has(id)) continue;
    seen.add(id);
    const job = tasks.find((each) => each.id === id);
    if (job?.state === "superseded" && job.replaced_by.length) todo.push(...job.replaced_by);
    else found.push(id);
  }
  return found;
}

/** The jobs a waiting job waits for. As in the queue, one in review no longer holds it up. */
export function blockers(task: QueueTask, tasks: QueueTask[]): QueueTask[] {
  if (!task.waiting) return [];
  const ids = dependencies(task, tasks);
  return tasks.filter((t) => ids.includes(t.id) && t.state !== "review" && t.state !== "done");
}

/** What a waiting job waits for: the job before it by name, or its turn. */
export function waitsFor(task: QueueTask, tasks: QueueTask[]): string {
  if (task.held) return "On hold";
  const [before] = blockers(task, tasks);
  if (before) return `After “${titleOf(before)}”`;
  return task.waiting ? "On hold" : "Next in line";
}

/**
 * Whether a waiting job will start with no one stepping in: it is next in line, backing off after
 * a try, or behind jobs that are running or will start by themselves. A closed gate, a failed job
 * before it or a job the queue does not know holds it.
 */
export function startsByItself(
  task: QueueTask,
  tasks: QueueTask[],
  behind: string[] = [],
): boolean {
  if (!task.waiting || task.waiting.startsWith("backing off")) return true;
  const known = dependencies(task, tasks).every((id) => tasks.some((t) => t.id === id));
  const before = blockers(task, tasks);
  const chain = [...behind, task.id];
  return (
    known &&
    before.length > 0 &&
    before.every(
      (t) =>
        t.state === "running" ||
        (t.state === "pending" && !chain.includes(t.id) && startsByItself(t, tasks, chain)),
    )
  );
}

/** When a job's last try ended, or when it last changed. */
export const endedAt = (task: QueueTask): string | null => task.last_attempt?.time ?? task.updated;

const time = (task: QueueTask) => Date.parse(endedAt(task) ?? "") || 0;
/** Sorts the job that ended last first. */
export const newestFirst = (a: QueueTask, b: QueueTask) => time(b) - time(a);

/** The jobs that ended well, newest first. */
export function finished(tasks: QueueTask[]): QueueTask[] {
  return tasks.filter((t) => t.state === "review" || t.state === "done").sort(newestFirst);
}

/**
 * The waiting jobs in the order they will run: those that can start first, then by priority. Jobs
 * on hold come last.
 */
export function upNext(tasks: QueueTask[]): QueueTask[] {
  return tasks
    .filter((task) => task.state === "pending" || (task.state === "blocked" && task.held))
    .sort(
      (a, b) =>
        Number(a.held) - Number(b.held) ||
        Number(Boolean(a.waiting)) - Number(Boolean(b.waiting)) ||
        a.priority - b.priority ||
        a.id.localeCompare(b.id),
    );
}

/** Whether a job's last try ended inside `[from, to)`. */
export function endedIn(task: QueueTask, from: number, to: number): boolean {
  const at = Date.parse(task.last_attempt?.time ?? "");
  return at >= from && at < to;
}

/** "10 min" or "5 h". */
export function roughly(minutes: number): string {
  return minutes < 90 ? `${Math.max(1, Math.round(minutes))} min` : `${Math.round(minutes / 60)} h`;
}

/** An agent as a job card shows it: its name, its face and the page it opens. */
export interface Agent {
  name: string;
  department: FaceGroup;
  page: string;
}

/** Who runs everyday jobs. */
const ATLAS: Agent = { name: "Atlas", department: "personal", page: "/personas/po-1-atlas" };

/** The agents that build, one for each worker of the queue, in the workers' order. */
const BUILDERS: Agent[] = (
  [
    ["Bedrock", "foundation"],
    ["Mantle", "mantle"],
    ["Basalt", "basalt"],
    ["Magma", "magma"],
    ["Core", "core"],
    ["Flint", "flint"],
    ["Geode", "geode"],
    ["Quartz", "quartz"],
  ] as const
).map(([name, department]) => ({
  name,
  department,
  page: `/personas/eng-0-${name.toLowerCase()}`,
}));

/** Past this many jobs at once, the working jobs show as rows instead of cards. */
export const FEW = 4;

/** Jobs that are taking long before the rest, so a long list never hides a stuck one. */
export function overdueFirst(tasks: QueueTask[]): QueueTask[] {
  return [...tasks].sort((a, b) => Number(b.overdue) - Number(a.overdue));
}

/** The agent of a worker, counted from 1. Past the named ones, a plain one wears its number. */
function builder(worker: number): Agent {
  return (
    BUILDERS[worker - 1] ?? {
      name: `Builder ${worker}`,
      department: "builder",
      // It has no page of its own; the number keeps the address of each one different.
      page: `/personas?builder=${worker}`,
    }
  );
}

/**
 * Everyone who works a queue that runs `workers` jobs at once, as the deck shows them; whoever has
 * no job sleeps. A builder whose worker is not switched on is left out: it is not resting.
 */
export function team(workers: number): Agent[] {
  return [...Array.from({ length: workers }, (_, index) => builder(index + 1)), ATLAS];
}

/**
 * Who has each running job, by job id. A build job belongs to the worker the queue names; from a
 * queue that names none, the job that started first is Bedrock's. Two build jobs never share an
 * agent, however many run. Everyday jobs are Atlas's.
 */
export function crew(tasks: QueueTask[]): Map<string, Agent> {
  const running = tasks.filter((task) => task.state === "running");
  const agents = new Map(running.map((task) => [task.id, ATLAS]));
  const taken = new Set<number>();
  const take = (task: QueueTask, worker: number) => {
    if (worker < 1 || taken.has(worker)) return false;
    taken.add(worker);
    agents.set(task.id, builder(worker));
    return true;
  };
  const building = running
    .filter((task) => task.job === "code")
    .sort((a, b) => (a.started ?? "").localeCompare(b.started ?? "") || a.id.localeCompare(b.id));
  const unnamed = building.filter((task) => !take(task, task.worker ?? 0));
  for (const task of unnamed) {
    let worker = 1;
    while (!take(task, worker)) worker += 1;
  }
  return agents;
}
