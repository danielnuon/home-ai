/**
 * @file Jobs at a glance: eight numbers in one card, four for right now and four for the pace of the
 * last 24 hours. Each is a tile that opens the jobs behind it.
 */
import { Link } from "react-router-dom";
import type { LocalQueueOverview } from "../../api/types";
import { averageMinutes, roughly } from "./words";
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

/** The last day's results, and how long the waiting jobs will take at that pace. */
export function pace(overview: LocalQueueOverview) {
  const sum = (key: "finished" | "failed") =>
    overview.activity.reduce((total, hour) => total + hour[key], 0);
  const passed = sum("finished");
  const tries = passed + sum("failed");
  const share = tries ? passed / tries : null;
  const average = averageMinutes(overview.tasks, Date.parse(overview.activity[0]?.hour ?? ""));
  const waiting = overview.counts.pending ?? 0;
  // Every waiting job at the usual length, plus the retries the pass rate predicts.
  const left = average && share ? (waiting * average) / share / WORKERS : null;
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
