/**
 * @file Jobs as rows, and the full list behind each number on the Jobs page (`?show=`), with the old
 * Live filters and a search. Every row opens its job.
 */
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import type { LocalQueueOverview, QueueTask, Row } from "../../api/types";
import { RowList } from "../../components/Rows";
import { spanWords } from "./Activity";
import {
  ago,
  endedAt,
  endedIn,
  finished,
  hasFailed,
  jobLink,
  jobLinkFrom,
  newestFirst,
  outcome,
  roughly,
  titleOf,
  upNext,
  waitsFor,
  whyFailed,
} from "./words";

/** The lists a number can open, in the order the filters show them. */
export const SHOWS = ["working", "next", "review", "finished", "failed", "day"] as const;
/** One of the lists. */
export type Show = (typeof SHOWS)[number];

/** Each list's name, on its filter and as the page's title. */
export const SHOW_WORDS: Record<Show, string> = {
  working: "Working",
  next: "Waiting",
  review: "In review",
  finished: "Finished",
  failed: "Failed",
  day: "Last 24 hours",
};

const FIRST = 50;
const HOUR = 3_600_000;

/** A job that ran: when it ended, how long it took and how it stands. */
export function finishedRow(task: QueueTask): Row {
  const took = task.last_attempt?.minutes;
  const meta = [
    ago(endedAt(task)),
    took ? `took ${roughly(took)}` : "",
    task.attempts > 1 ? `${task.attempts} tries` : "",
  ];
  return {
    id: task.id,
    title: titleOf(task),
    meta: meta.filter(Boolean).join(" · "),
    status: outcome(task),
    href: jobLink(task),
  };
}

/** A failed job: why it stopped. */
export const failedRow = (task: QueueTask): Row => ({
  ...finishedRow(task),
  meta: `${whyFailed(task)} · ${ago(endedAt(task))}`,
});

/** A waiting job: what it waits for. */
export const nextRow = (task: QueueTask, tasks: QueueTask[]): Row => ({
  id: task.id,
  title: titleOf(task),
  meta: waitsFor(task, tasks),
  status: null,
  href: jobLink(task),
});

/** The jobs behind one number, or, with `hour`, those whose last try ended in that hour. */
export function jobsFor(
  show: Show,
  { tasks, activity }: LocalQueueOverview,
  hour: string | null = null,
): QueueTask[] {
  const inState = (state: QueueTask["state"]) => tasks.filter((task) => task.state === state);
  const from = Date.parse(hour ?? activity[0]?.hour ?? "");
  const lists: Record<Show, () => QueueTask[]> = {
    working: () => inState("running"),
    next: () => upNext(tasks),
    review: () => inState("review").sort(newestFirst),
    finished: () => finished(tasks),
    failed: () => tasks.filter(hasFailed).sort(newestFirst),
    day: () =>
      tasks.filter((task) => endedIn(task, from, hour ? from + HOUR : Infinity)).sort(newestFirst),
  };
  return lists[show]();
}

/** A job's row in a full list, by how it stands. */
function rowFor(task: QueueTask, show: Show, tasks: QueueTask[]): Row {
  if (show === "next") return nextRow(task, tasks);
  return hasFailed(task) ? failedRow(task) : finishedRow(task);
}

/** The filters, each with its count; the one shown is scrolled into view. */
function Filters({ overview, show }: { overview: LocalQueueOverview; show: Show }) {
  return (
    <nav className="live-filters" aria-label="Which jobs">
      {SHOWS.map((key) => (
        <Link
          key={key}
          replace
          to={`/agents?show=${key}`}
          className="live-filter"
          aria-current={show === key ? "page" : undefined}
          ref={(element) => {
            if (show === key) element?.scrollIntoView?.({ inline: "center", block: "nearest" });
          }}
        >
          {SHOW_WORDS[key]}{" "}
          <span className="mono">
            {key === "finished" ? overview.finished_total : jobsFor(key, overview).length}
          </span>
        </Link>
      ))}
    </nav>
  );
}

/** Every job behind a number, with the filters and a search. */
export function JobList({
  overview,
  show,
  hour,
}: {
  overview: LocalQueueOverview;
  show: Show;
  hour: string | null;
}) {
  const [params] = useSearchParams();
  const [words, setWords] = useState("");
  const [count, setCount] = useState(FIRST);
  const needle = words.trim().toLowerCase();
  const found = jobsFor(show, overview, hour).filter((task) =>
    titleOf(task).toLowerCase().includes(needle),
  );
  const listed = finished(overview.tasks).length;
  const cut = show === "finished" && listed < overview.finished_total;
  const rows = found.slice(0, count).map((task) => ({
    ...rowFor(task, show, overview.tasks),
    href: jobLinkFrom(params, task),
  }));
  return (
    <>
      <Filters overview={overview} show={show} />
      <input
        className="field"
        type="search"
        aria-label="Search these jobs"
        placeholder="Search these jobs"
        value={words}
        onChange={(event) => setWords(event.target.value)}
      />
      {hour && <p className="muted small">{spanWords(hour)}</p>}
      {cut && (
        <p className="muted small">
          The newest {listed} of {overview.finished_total}. Older ones aren’t kept on this page.
        </p>
      )}
      <RowList rows={rows} empty={needle ? "No job matches." : "No jobs here."} />
      {found.length > count && (
        <button type="button" className="btn" onClick={() => setCount(count + FIRST)}>
          Show more
        </button>
      )}
    </>
  );
}
