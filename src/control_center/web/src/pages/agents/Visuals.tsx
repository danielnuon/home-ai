/**
 * @file Local agents' pictures: tiles with a 24-hour trend, the queue as one bar by state, a live
 * card for each running agent with a ticking clock against its time limit, and an hourly chart of
 * finished and failed tasks (decision 230). Every picture has its numbers in words beside it.
 */
import { useEffect, useState } from "react";
import { useLocalQueueRun } from "../../api/queries";
import type { LocalQueueOverview, Metric, QueueHour, QueueTask } from "../../api/types";
import { MetricTiles } from "../../components/Rows";
import { StatusText } from "../../design/status";
import { commandLine, latestCommands, routeLine, SHOWN, stepLine } from "./Timeline";

type State = QueueTask["state"];

/** Each state's color and words, in the bar's order. */
const STATES: { state: State; label: string; color: string }[] = [
  { state: "running", label: "Running", color: "var(--mist-fill)" },
  { state: "pending", label: "Queued", color: "var(--line-strong)" },
  { state: "review", label: "Ready for review", color: "var(--sand-fill)" },
  { state: "blocked", label: "Failed", color: "var(--clay-fill)" },
  { state: "done", label: "Merged", color: "var(--data-1)" },
  { state: "superseded", label: "Split", color: "var(--data-3)" },
  { state: "cancelled", label: "Cancelled", color: "var(--raised)" },
];

/** "mm:ss" or "h:mm:ss" since `from`. */
export function clock(from: string, now: number): string {
  const total = Math.max(0, Math.floor((now - Date.parse(from)) / 1000));
  const h = Math.floor(total / 3600);
  const mm = String(Math.floor((total % 3600) / 60)).padStart(2, "0");
  const ss = String(total % 60).padStart(2, "0");
  return h ? `${h}:${mm}:${ss}` : `${mm}:${ss}`;
}

/** The current time, every second while mounted. */
function useNow(): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  return now;
}

const series = (activity: QueueHour[], key: "started" | "finished" | "failed") =>
  activity.map((hour) => hour[key]);
const sum = (values: number[]) => values.reduce((a, b) => a + b, 0);
/** "N … in 24 h" with the unit kept on the number's line. */
const day = (count: number, what: string) => `${count} ${what} in 24\u00a0h`;

/** Counts by state, each with its trend over the last 24 hours where the queue reports one. */
export function QueueTiles({ overview }: { overview: LocalQueueOverview }) {
  const n = (state: State) => String(overview.counts[state] ?? 0);
  const started = series(overview.activity, "started");
  const finished = series(overview.activity, "finished");
  const failed = series(overview.activity, "failed");
  const metrics: Metric[] = [
    {
      name: "Running",
      value: n("running"),
      status: { status: "in_progress", label: day(sum(started), "started") },
      spark: started,
      sampled_at: null,
    },
    {
      name: "Ready for review",
      value: n("review"),
      status: { status: "healthy", label: day(sum(finished), "finished") },
      spark: finished,
      sampled_at: null,
    },
    {
      name: "Failed",
      value: n("blocked"),
      status: {
        status: (overview.counts.blocked ?? 0) > 0 ? "problem" : "healthy",
        label: day(sum(failed), "failed runs"),
      },
      spark: failed,
      sampled_at: null,
    },
    { name: "Queued", value: n("pending"), status: null, spark: [], sampled_at: null },
    { name: "Merged", value: n("done"), status: null, spark: [], sampled_at: null },
  ];
  return (
    <div className="agents-tiles">
      <MetricTiles metrics={metrics} />
    </div>
  );
}

/** Every task as one bar, a segment per state, with the counts in a legend; `bare` drops the card. */
export function QueueBar({
  counts,
  bare = false,
}: {
  counts: Record<string, number>;
  bare?: boolean;
}) {
  const shown = STATES.filter(({ state }) => (counts[state] ?? 0) > 0);
  if (shown.length === 0) return null;
  return (
    <div className={bare ? "stack" : "card stack"}>
      <div className="queue-bar" aria-hidden="true">
        {shown.map(({ state, color }) => (
          <span key={state} style={{ flexGrow: counts[state], background: color }} />
        ))}
      </div>
      <ul className="legend small">
        {shown.map(({ state, label, color }) => (
          <li key={state}>
            <span className="swatch" style={{ background: color }} aria-hidden="true" />
            {label} · {counts[state]}
          </li>
        ))}
      </ul>
    </div>
  );
}

/** The step it is on, where it runs, and its latest commands, from its timeline (decision 257). */
function RunSteps({ task }: { task: QueueTask }) {
  const shown = SHOWN.has(task.data_class);
  const { data: run } = useLocalQueueRun(shown ? task.id : null, task.attempts);
  if (!shown) return <span className="muted small">Restricted job: steps stay on the Mac.</span>;
  if (!run) return null;
  const commands = latestCommands(run);
  return (
    <>
      <span className="small">
        {stepLine(run)} · {routeLine(run)}
      </span>
      {commands.length > 0 && (
        <ul className="run-commands muted small" aria-label="Latest commands">
          {commands.map((command, index) => (
            <li key={index}>
              <code>{commandLine(command.command)}</code>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

/** A running agent: a ticking clock, and how far into its time limit it is. */
function RunCard({ task, now }: { task: QueueTask; now: number }) {
  const limitMs = (task.minutes + 20) * 60_000;
  const used = task.started ? (now - Date.parse(task.started)) / limitMs : 0;
  const over = task.overdue || used > 1;
  return (
    <div className="card run-card">
      <span className="row-title">
        <span className="live-dot" aria-hidden="true" />
        {task.title}
      </span>
      <span className="muted small">
        {task.id} · attempt {task.attempts} of {task.max_attempts}
      </span>
      <span
        className="run-clock"
        role="timer"
        aria-label={`Running for ${task.started ? clock(task.started, now) : "a moment"}`}
      >
        {task.started ? clock(task.started, now) : "starting"}
      </span>
      <span className={`progress${over ? " over" : ""}`} aria-hidden="true">
        <span style={{ transform: `scaleX(${Math.min(Math.max(used, 0), 1)})` }} />
      </span>
      <span className="muted small">
        Limit {task.minutes + 20} min, with the queue's 20-minute margin
      </span>
      <RunSteps task={task} />
      {over && (
        <StatusText value={{ status: "attention", label: "Running long" }} className="small" />
      )}
    </div>
  );
}

/** One live card per running agent; with `onOpen`, tapping one opens its timeline. */
export function LiveRuns({
  tasks,
  onOpen,
}: {
  tasks: QueueTask[];
  onOpen?: (task: QueueTask) => void;
}) {
  const now = useNow();
  const running = tasks.filter((task) => task.state === "running");
  if (running.length === 0) return <p className="list empty">No agent is running.</p>;
  return (
    <div className="grid-tiles run-grid">
      {running.map((task) =>
        onOpen ? (
          <button
            key={task.id}
            type="button"
            className="run-card-button"
            onClick={() => onOpen(task)}
          >
            <RunCard task={task} now={now} />
            <span className="visually-hidden">Open its timeline</span>
          </button>
        ) : (
          <RunCard key={task.id} task={task} now={now} />
        ),
      )}
    </div>
  );
}

/** The chart's totals in words. */
function ActivityLegend({ activity }: { activity: QueueHour[] }) {
  return (
    <ul className="legend small">
      <li>
        <span className="swatch" style={{ background: "var(--data-1)" }} aria-hidden="true" />
        Finished · {sum(series(activity, "finished"))}
      </li>
      <li>
        <span className="swatch" style={{ background: "var(--clay-fill)" }} aria-hidden="true" />
        Failed attempts · {sum(series(activity, "failed"))}
      </li>
    </ul>
  );
}

const CHART_W = 240;
const CHART_H = 80;

/** Finished and failed tasks per hour over the last 24 hours, stacked, with the totals in words. */
export function ActivityChart({ activity }: { activity: QueueHour[] }) {
  if (activity.length === 0) return null;
  const top = Math.max(1, ...activity.map((h) => h.finished + h.failed));
  const step = CHART_W / activity.length;
  const bar = Math.max(step - 2, 1);
  const y = (value: number) => (value / top) * (CHART_H - 2);
  const label = (hour: QueueHour) =>
    new Date(hour.hour).toLocaleTimeString([], { hour: "numeric" });
  return (
    <div className="card stack">
      <svg
        className="activity-chart"
        viewBox={`0 0 ${CHART_W} ${CHART_H}`}
        preserveAspectRatio="none"
        aria-hidden="true"
      >
        {activity.map((hour, index) => {
          const finished = y(hour.finished);
          const failed = y(hour.failed);
          const base = CHART_H - 1;
          return (
            <g key={hour.hour}>
              <rect
                className="finished"
                x={index * step}
                y={base - finished}
                width={bar}
                height={finished}
                rx={1}
              />
              <rect
                className="failed"
                x={index * step}
                y={base - finished - failed}
                width={bar}
                height={failed}
                rx={1}
              />
            </g>
          );
        })}
        <line className="base" x1={0} x2={CHART_W} y1={CHART_H - 0.5} y2={CHART_H - 0.5} />
      </svg>
      <div className="activity-axis muted small" aria-hidden="true">
        {activity
          .filter((_, index) => index % 6 === 0)
          .map((hour) => (
            <span key={hour.hour}>{label(hour)}</span>
          ))}
      </div>
      <ActivityLegend activity={activity} />
    </div>
  );
}
