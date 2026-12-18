/**
 * @file Local agents: what the Mac's local coding agents are working on (decision 230's queue).
 *
 * Read-only by design. The queue runs as the Owner and exports a copy of its state for Brain; this
 * page shows that copy and has no control that starts, stops or edits a task. Reviews and retries
 * stay with Claude threads and the queue's own control folder.
 */
import { useSearchParams } from "react-router-dom";
import { useLocalQueue } from "../api/queries";
import type { LocalQueueOverview, QueueTask, Row, StatusLabel } from "../api/types";
import { Page, Section } from "../components/Page";
import { QueryState } from "../components/QueryState";
import { RowList } from "../components/Rows";
import { clockTime } from "../design/time";
import { TimelineSheet } from "./agents/Timeline";
import { ActivityChart, LiveRuns, QueueBar, QueueTiles } from "./agents/Visuals";

/** "just now", "12 min ago", "3 h ago" or "2 d ago". */
export function ago(at: string | null, now = Date.now()): string {
  if (!at) return "never";
  const minutes = Math.round((now - Date.parse(at)) / 60_000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  if (minutes < 48 * 60) return `${Math.round(minutes / 60)} h ago`;
  return `${Math.round(minutes / 1440)} d ago`;
}

const STATE_LABEL: Record<QueueTask["state"], StatusLabel> = {
  running: { status: "in_progress", label: "Running" },
  pending: { status: "neutral", label: "Queued" },
  review: { status: "healthy", label: "Ready for review" },
  done: { status: "healthy", label: "Merged" },
  blocked: { status: "problem", label: "Failed" },
  cancelled: { status: "neutral", label: "Cancelled" },
  superseded: { status: "neutral", label: "Split" },
};

/** The status words for a task; a run past its time limit is flagged. */
export function taskStatus(task: QueueTask): StatusLabel {
  if (task.overdue) return { status: "attention", label: "Running long" };
  return STATE_LABEL[task.state];
}

const join = (...parts: (string | null | undefined | false)[]) => parts.filter(Boolean).join(" · ");

/** The muted line under a task: what it is doing or waiting on, and its attempts. */
const META: Record<QueueTask["state"], (task: QueueTask, tries: string) => string> = {
  running: (task, tries) => join(task.id, tries, task.started && `started ${ago(task.started)}`),
  pending: (task, tries) =>
    join(task.id, task.waiting ?? "next in line", task.attempts > 0 && `${tries} failed`),
  review: (task) => join(task.branch ?? task.id, task.note || "checks passed"),
  blocked: (task) => {
    const how = task.last_attempt?.exit_status;
    const why = `${task.note || "failed"}${how ? ` (${how})` : ""}`;
    return join(task.id, why, `tried ${task.attempts} of ${task.max_attempts}`);
  },
  done: (task) => join(task.id, task.updated && ago(task.updated)),
  cancelled: (task) => join(task.id, task.updated && ago(task.updated)),
  superseded: (task) => join(task.id, `split into ${task.replaced_by.join(", ") || "other tasks"}`),
};

/** "Draft · as arc-1-blueprint" for a non-code job or one with a persona; "" for a plain code job. */
export function jobLabel(task: QueueTask): string {
  const kind = task.job === "code" ? null : task.job.charAt(0).toUpperCase() + task.job.slice(1);
  return join(kind, task.persona && `as ${task.persona}`);
}

/** The muted line under a task. */
export function taskMeta(task: QueueTask): string {
  const line = META[task.state](task, `attempt ${task.attempts} of ${task.max_attempts}`);
  return join(jobLabel(task), line);
}

/** A task that has run opens its latest attempt's timeline (decision 257). */
const toRow = (task: QueueTask): Row => ({
  id: task.id,
  title: task.title,
  meta: taskMeta(task),
  status: taskStatus(task),
  href: task.attempts > 0 ? `?job=${encodeURIComponent(task.id)}` : null,
});

/** The tasks in one state, lowest priority number first, as rows. */
function rowsIn(overview: LocalQueueOverview, state: QueueTask["state"]): Row[] {
  return overview.tasks
    .filter((task) => task.state === state)
    .sort((a, b) => a.priority - b.priority || a.id.localeCompare(b.id))
    .map(toRow);
}

/** "2 running · 31 queued · 7 ready for review · 7 failed · 41 merged". */
export function countLine(counts: Record<string, number>): string {
  const order: [QueueTask["state"], string][] = [
    ["running", "running"],
    ["pending", "queued"],
    ["review", "ready for review"],
    ["blocked", "failed"],
    ["done", "merged"],
    ["cancelled", "cancelled"],
    ["superseded", "split"],
  ];
  const parts = order.filter(([state]) => counts[state]).map(([s, w]) => `${counts[s]} ${w}`);
  return parts.join(" · ") || "No tasks";
}

/** Failed or set-aside tasks that were split or rewritten, each with what replaced it. */
function Split({ overview }: { overview: LocalQueueOverview }) {
  const rows = rowsIn(overview, "superseded");
  if (rows.length === 0) return null;
  return (
    <Section title="Split into smaller tasks">
      <details className="card">
        <summary>{rows.length} replaced by smaller or rewritten tasks</summary>
        <RowList rows={rows} />
      </details>
    </Section>
  );
}

/** Tasks that are finished or set aside, folded away. */
function Finished({ overview }: { overview: LocalQueueOverview }) {
  const rows = [...rowsIn(overview, "done"), ...rowsIn(overview, "cancelled")];
  if (rows.length === 0) return null;
  return (
    <Section title="Finished">
      <details className="card">
        <summary>{rows.length} merged or cancelled</summary>
        <RowList rows={rows} />
      </details>
    </Section>
  );
}

/** The review lists Claude threads keep beside the queue, shown as they wrote them. */
function ReviewLists({ overview }: { overview: LocalQueueOverview }) {
  return (
    <Section title="Claude's review lists" aside="Written by Claude threads">
      {overview.reviews.length === 0 ? (
        <p className="list empty">No review list yet.</p>
      ) : (
        overview.reviews.map((review) => (
          <details key={review.name} className="card">
            <summary>{review.name.replace(/^REVIEW-/, "")}</summary>
            <pre className="review-text" tabIndex={0} style={{ whiteSpace: "pre-wrap" }}>
              {review.text}
            </pre>
          </details>
        ))
      )}
    </Section>
  );
}

/** The queue as last reported, with the timeline sheet of the job named in `?job=`. */
function Queue({ overview }: { overview: LocalQueueOverview }) {
  const [params, setParams] = useSearchParams();
  const jobId = params.get("job");
  const job = overview.tasks.find((task) => task.id === jobId) ?? null;
  const close = () => setParams({}, { replace: true });
  const events: Row[] = overview.events.map((event, index) => ({
    id: `${index}`,
    title: `${event.task} ${event.event}`,
    meta: [event.time ? clockTime(event.time) : "", event.note].filter(Boolean).join(" · "),
    status: null,
    href: null,
  }));
  return (
    <>
      {overview.stale && (
        <p className="card status-attention" role="status">
          ▲ The queue has not reported since {ago(overview.updated)}. It reports each time launchd
          starts it, every 15 minutes, so it may not be running.
        </p>
      )}
      <Section title="Now running">
        <LiveRuns tasks={overview.tasks} onOpen={(task) => setParams({ job: task.id })} />
      </Section>
      <QueueTiles overview={overview} />
      <QueueBar counts={overview.counts} />
      <Section title="Ready for Claude's review">
        <RowList rows={rowsIn(overview, "review")} empty="Nothing waiting for review." />
      </Section>
      <Section title="Failed">
        <RowList rows={rowsIn(overview, "blocked")} empty="No failed tasks." />
      </Section>
      <Section title="Queued">
        <RowList rows={rowsIn(overview, "pending")} empty="Nothing queued." />
      </Section>
      <Section title="Last 24 hours">
        <ActivityChart activity={overview.activity} />
      </Section>
      <ReviewLists overview={overview} />
      <Section title="Recent activity">
        <RowList rows={events} empty="No activity yet." />
      </Section>
      <Split overview={overview} />
      <Finished overview={overview} />
      <TimelineSheet task={job} onClose={close} />
    </>
  );
}

/** The Local agents page. */
export default function LocalAgents() {
  const query = useLocalQueue();
  return (
    <QueryState query={query}>
      {(overview) => (
        <Page
          title="Jobs"
          subtitle={
            overview.available ? (
              <>
                <span className={`live-dot${overview.stale ? " stale" : ""}`} aria-hidden="true" />
                {overview.stale ? "Not reporting" : "Live"} · {countLine(overview.counts)} ·
                reported {ago(overview.updated)} · view only
              </>
            ) : (
              "What the local coding agents are working on · view only"
            )
          }
        >
          {overview.available ? (
            <Queue overview={overview} />
          ) : (
            <p className="card muted">{overview.problem}</p>
          )}
        </Page>
      )}
    </QueryState>
  );
}
