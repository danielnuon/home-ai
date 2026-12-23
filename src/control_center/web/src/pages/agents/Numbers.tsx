/**
 * @file Jobs at a glance: eight numbers in one card, four for right now and four for the pace of the
 * last 24 hours. Each is a tile that opens the jobs behind it.
 */
import { Link } from "react-router-dom";
import type { LocalQueueOverview, QueueTask } from "../../api/types";
import { averageMinutes, roughly, startsByItself } from "./words";
import type { Show } from "./JobLists";

/** How many jobs the queue runs at once. */
const WORKERS = 2;

interface Cell {
  to: Show;
  label: string;
  value: string;
  unit?: string;
  tone?: string;
}

/**
 * Minutes until the queue runs dry: what the running jobs have left, then every waiting job that
 * starts by itself, with the retries the pass rate predicts. Null while the pace is not known.
 */
function minutesLeft(
  tasks: QueueTask[],
  average: number | null,
  share: number | null,
  now: number,
): number | null {
  const running = tasks.filter((task) => task.state === "running");
  const ready = tasks.filter((task) => task.state === "pending" && startsByItself(task, tasks));
  if (running.length + ready.length === 0) return 0;
  if (!average || !share) return null;
  const spent = (task: QueueTask) => (now - (Date.parse(task.started ?? "") || now)) / 60_000;
  const rest = running.reduce((sum, task) => sum + Math.max(0, average - spent(task)), 0);
  return (rest + (ready.length * average) / share) / WORKERS;
}

/** The last day's results, and how long the jobs that can run will take at that pace. */
export function pace(overview: LocalQueueOverview, now = Date.now()) {
  const sum = (key: "finished" | "failed") =>
    overview.activity.reduce((total, hour) => total + hour[key], 0);
  const passed = sum("finished");
  const tries = passed + sum("failed");
  const share = tries ? passed / tries : null;
  const average = averageMinutes(overview.tasks, Date.parse(overview.activity[0]?.hour ?? ""));
  const left = minutesLeft(overview.tasks, average, share, now);
  return { passed, share, average, left };
}

/** A length of time as a tile's value and unit; a dash when it is not known. */
function lasting(minutes: number | null, about = ""): Pick<Cell, "value" | "unit"> {
  if (minutes === null) return { value: "–" };
  if (minutes === 0) return { value: "0", unit: "min" };
  const [value, unit] = roughly(minutes).split(" ");
  return { value: `${about}${value}`, unit };
}

/** One row of tiles under its name. */
function Tiles({ name, cells }: { name: string; cells: Cell[] }) {
  return (
    <div className="jobs-number-row">
      <span className="muted small">{name}</span>
      <div>
        {cells.map((cell) => (
          <Link key={cell.label} to={`/agents?show=${cell.to}`}>
            <span className={`jobs-number ${cell.tone ?? ""}`}>
              {cell.value}
              {cell.unit && (
                <>
                  {" "}
                  <small>{cell.unit}</small>
                </>
              )}
            </span>{" "}
            <span className="muted jobs-number-name">{cell.label}</span>
          </Link>
        ))}
      </div>
    </div>
  );
}

/** The card. */
export function Numbers({ overview }: { overview: LocalQueueOverview }) {
  const count = (state: string) => overview.counts[state] ?? 0;
  const { passed, share, average, left } = pace(overview);
  const failed = count("blocked");
  return (
    <nav className="card jobs-numbers" aria-label="At a glance">
      <Tiles
        name="Right now"
        cells={[
          {
            to: "working",
            label: "Working",
            value: `${count("running")}`,
            tone: "status-in_progress",
          },
          { to: "next", label: "Waiting", value: `${count("pending")}` },
          { to: "review", label: "In review", value: `${count("review")}` },
          {
            to: "failed",
            label: "Failed",
            value: `${failed}`,
            tone: failed ? "status-problem" : "",
          },
        ]}
      />
      <Tiles
        name="Pace, last 24 hours"
        cells={[
          { to: "day", label: "Finished", value: `${passed}`, tone: "status-healthy" },
          {
            to: "day",
            label: "Passed",
            value: share === null ? "–" : `${Math.round(share * 100)}%`,
          },
          { to: "day", label: "Per job", ...lasting(average) },
          { to: "next", label: "Time left", ...lasting(left, "~") },
        ]}
      />
    </nav>
  );
}
