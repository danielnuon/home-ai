/**
 * @file A job's step timeline (decision 257): what the agent said it was doing at each step, the
 * commands it ran with their exit status and a scrubbed excerpt of their output, and the files it
 * changed. The queue copies it into Brain's export every 10 seconds while the job runs, so an open
 * timeline streams. Restricted jobs are never in that export; they need the root daemon and a
 * passkey, which is not built yet. View only.
 */
import { useSearchParams } from "react-router-dom";
import type { QueueRun, QueueRunStep, QueueTask } from "../../api/types";
import { useLocalQueueRun } from "../../api/queries";
import { ApiError } from "../../api/client";
import { Section } from "../../components/Page";
import { StatusText } from "../../design/status";
import { RowList } from "../../components/Rows";
import { blockers, jobLinkFrom, outcome, SHOWN, titleOf, waitsFor } from "./words";
import { Sheet } from "../../components/Sheet";
import { clockTime } from "../../design/time";

/** "Local · Qwen3.6-35B-A3B-OptiQ-4bit" or "Burst · <model>": the model without its publisher. */
export function routeLine(run: QueueRun): string {
  const where = run.route === "burst" ? "Burst" : "Local";
  const model = run.model?.split("/").pop();
  return model ? `${where} · ${model}` : where;
}

/** A command's first line, with how many more it has (a heredoc writes a whole file). */
export function commandLine(command: string): string {
  const lines = command.split("\n");
  if (lines.length === 1) return command;
  return `${lines[0]} … (${lines.length - 1} more lines)`;
}

/** The last numbered step the agent took, or 0 before its first. */
function lastStep(run: QueueRun): number {
  return run.steps.reduce((top, step) => Math.max(top, step.step), 0);
}

/** "exit 0", "exit 1" or "did not run". */
const exitWord = (code: number | null) => (code === null ? "did not run" : `exit ${code}`);

/** One step: what the agent said, then its commands folded under one line. */
function Step({ step }: { step: QueueRunStep }) {
  const failed = step.commands.some((command) => command.exit !== 0);
  const n = step.commands.length;
  return (
    <li className="timeline-step">
      <p className="timeline-reason">{step.reason || "No reason given."}</p>
      {n > 0 && (
        <details className="timeline-command">
          <summary className="muted small">
            {step.time && `${clockTime(step.time)} · `}
            {n === 1 ? "1 command" : `${n} commands`}
            {failed && <span className="status-attention"> · ▲ hit a problem</span>}
          </summary>
          {step.commands.map((command, index) => (
            <div key={index} className="stack timeline-output-box">
              <code>{command.command}</code>
              <span className="muted small">{exitWord(command.exit)}</span>
              {command.excerpt && (
                <pre className="timeline-output" tabIndex={0}>
                  {command.excerpt}
                </pre>
              )}
            </div>
          ))}
        </details>
      )}
      {step.approvals.map((approval, index) => (
        <span key={`a${index}`} className="small">
          Asked you: {approval.action} · {approval.outcome}
        </span>
      ))}
    </li>
  );
}

const minutesOf = (run: QueueRun) =>
  run.started && run.updated
    ? Math.max(1, Math.round((Date.parse(run.updated) - Date.parse(run.started)) / 60_000))
    : null;

/** How it stands, what it changed, then every step, newest first while it works. */
function TimelineBody({ run, task }: { run: QueueRun; task: QueueTask }) {
  const steps = run.steps.filter((step) => !step.final);
  const files = run.steps.flatMap((step) => step.files);
  const minutes = minutesOf(run);
  const ordered = run.running ? [...steps].reverse() : steps;
  return (
    <div className="stack" style={{ ["--gap" as string]: "var(--space-6)" }}>
      <div className="row wrap small">
        <StatusText value={outcome(task)} className="chip" />
        <span className="muted">
          {!run.running && minutes !== null && `Took ${minutes} min · `}
          {lastStep(run)} steps · {run.route === "burst" ? "off this Mac" : "on this Mac"}
        </span>
      </div>
      {files.length > 0 && (
        <Section title="What changed">
          <ul className="list timeline-files small">
            {files.map((file) => (
              <li key={file.path} className="list-row">
                <span className="grow">{file.path.split("/").pop()}</span>
                <span className="muted">
                  {file.added === null ? "changed" : `+${file.added} −${file.removed ?? 0}`}
                </span>
              </li>
            ))}
          </ul>
        </Section>
      )}
      <Section title="What it did and why" aside={run.running ? "Newest first" : undefined}>
        {ordered.length === 0 ? (
          <p className="list empty">No steps yet.</p>
        ) : (
          <ol className="timeline">
            {ordered.map((step) => (
              <Step key={step.step} step={step} />
            ))}
          </ol>
        )}
      </Section>
      <details className="muted small">
        <summary>Technical details</summary>
        <p>
          {task.id} · try {run.attempt} of {task.max_attempts} · {routeLine(run)}
          {task.branch && ` · ${task.branch}`}
        </p>
      </details>
    </div>
  );
}

/** What the sheet says when there is no timeline to show. */
function Missing({ task, error }: { task: QueueTask; error: unknown }) {
  if (!SHOWN.has(task.data_class)) {
    return (
      <p className="card muted">
        This is a {task.data_class} job, so its timeline stays on the Mac. Viewing it with your
        passkey is not built yet.
      </p>
    );
  }
  if (error instanceof ApiError && error.status === 404) {
    return (
      <p className="card muted">
        No timeline for this attempt. Runs from before timelines were added, and runs older than 90
        days, have none.
      </p>
    );
  }
  return <p className="card muted">The timeline could not be loaded.</p>;
}

/** A waiting job: what it waits for and what waits on it, each of which opens. */
function Waiting({ task, tasks }: { task: QueueTask; tasks: QueueTask[] }) {
  const [params] = useSearchParams();
  const before = blockers(task, tasks);
  const after = tasks.filter((t) => t.depends_on.includes(task.id) && t.state === "pending");
  const row = (t: QueueTask) => ({
    id: t.id,
    title: titleOf(t),
    meta: "",
    status: outcome(t),
    href: jobLinkFrom(params, t),
  });
  return (
    <div className="stack" style={{ ["--gap" as string]: "var(--space-6)" }}>
      <div className="row wrap small">
        <StatusText value={outcome(task)} className="chip" />
        <span className="muted">
          {waitsFor(task, tasks)} · up to {task.minutes} min once it starts
        </span>
      </div>
      {before.length > 0 && (
        <Section title="Waits for">
          <RowList rows={before.map(row)} />
        </Section>
      )}
      {after.length > 0 && (
        <Section title="Waiting on this">
          <RowList rows={after.map(row)} />
        </Section>
      )}
      <details className="muted small">
        <summary>Technical details</summary>
        <p>
          {/* An id describes its job, so a private job's stays off the page. */}
          {SHOWN.has(task.data_class) && `${task.id} · `}
          {task.max_attempts} tries at most
        </p>
      </details>
    </div>
  );
}

/** The sheet's body: the timeline once it has loaded, else why there is none. */
function SheetBody({ task, tasks }: { task: QueueTask; tasks: QueueTask[] }) {
  const shown = SHOWN.has(task.data_class);
  const query = useLocalQueueRun(shown && task.attempts ? task.id : null, task.attempts);
  if (task.state === "pending" && task.attempts === 0) return <Waiting task={task} tasks={tasks} />;
  if (shown && query.data) return <TimelineBody run={query.data} task={task} />;
  if (shown && query.isLoading) return <p className="muted">Loading…</p>;
  return <Missing task={task} error={query.error} />;
}

/** The timeline sheet for one task's latest attempt; closed when `task` is null. */
export function TimelineSheet({
  task,
  tasks,
  onClose,
}: {
  task: QueueTask | null;
  tasks: QueueTask[];
  onClose: () => void;
}) {
  return (
    <Sheet open={task !== null} title={task ? titleOf(task) : "Timeline"} onClose={onClose}>
      {task && <SheetBody task={task} tasks={tasks} />}
    </Sheet>
  );
}
