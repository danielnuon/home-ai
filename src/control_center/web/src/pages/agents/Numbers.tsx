/**
 * @file Jobs at a glance: eight numbers in one card, four for right now and four for the pace of the
 * last 24 hours. Each is a tile that opens the jobs behind it.
 */
import type { LocalQueueOverview, QueueTask } from "../../api/types";
import { NumberTiles, type NumberCell } from "../../components/NumberTiles";
import { hasFailed, roughly, startsByItself, upNext } from "./words";
import type { Show } from "./JobLists";

const list = (show: Show) => `/agents?show=${show}`;

/**
 * Minutes until the queue runs dry: what the running jobs have left, then every waiting job that
 * starts by itself, with the retries the pass rate predicts. Null while the pace is not known.
 */
function minutesLeft(
  tasks: QueueTask[],
  average: number | null,
  share: number | null,
  now: number,
  workers: number,
): number | null {
  const running = tasks.filter((task) => task.state === "running");
  const ready = tasks.filter((task) => task.state === "pending" && startsByItself(task, tasks));
  if (running.length + ready.length === 0) return 0;
  if (!average || !share) return null;
  const spent = (task: QueueTask) => (now - (Date.parse(task.started ?? "") || now)) / 60_000;
  const rest = running.reduce((sum, task) => sum + Math.max(0, average - spent(task)), 0);
  return (rest + (ready.length * average) / share) / workers;
}

/** The last day's results, and how long the jobs that start by themselves take at that pace. */
export function pace(overview: LocalQueueOverview, now = Date.now()) {
  const sum = (key: "finished" | "failed" | "ran" | "minutes") =>
    overview.activity.reduce((total, hour) => total + hour[key], 0);
  const passed = sum("finished");
  const tries = passed + sum("failed");
  const share = tries ? passed / tries : null;
  const ran = sum("ran");
  const average = ran ? sum("minutes") / ran : null;
  const left = minutesLeft(overview.tasks, average, share, now, overview.workers);
  return { passed, share, average, left };
}

/** A length of time as a tile's value and unit; a dash when it is not known. */
function lasting(minutes: number | null, about = ""): Pick<NumberCell, "value" | "unit"> {
  if (minutes === null) return { value: "–" };
  if (minutes === 0) return { value: "0", unit: "min" };
  const [value, unit] = roughly(minutes).split(" ");
  return { value: `${about}${value}`, unit };
}

/** The card. */
export function Numbers({ overview }: { overview: LocalQueueOverview }) {
  const count = (state: string) => overview.counts[state] ?? 0;
  const { passed, share, average, left } = pace(overview);
  const failed = overview.tasks.filter(hasFailed).length;
  return (
    <nav className="card jobs-numbers" aria-label="At a glance">
      <NumberTiles
        name="Right now"
        cells={[
          {
            to: list("working"),
            label: "Working",
            value: `${count("running")}`,
            tone: "status-in_progress",
          },
          { to: list("next"), label: "Waiting", value: `${upNext(overview.tasks).length}` },
          { to: list("review"), label: "In review", value: `${count("review")}` },
          {
            to: list("failed"),
            label: "Failed",
            value: `${failed}`,
            tone: failed ? "status-problem" : "",
          },
        ]}
      />
      <NumberTiles
        name="Pace, last 24 hours"
        cells={[
          { to: list("day"), label: "Passed", value: `${passed}`, tone: "status-healthy" },
          {
            to: list("day"),
            label: "Pass rate",
            value: share === null ? "–" : `${Math.round(share * 100)}%`,
          },
          { to: list("day"), label: "Per try", ...lasting(average) },
          { to: list("next"), label: "Lined up", ...lasting(left, "~") },
        ]}
      />
    </nav>
  );
}
