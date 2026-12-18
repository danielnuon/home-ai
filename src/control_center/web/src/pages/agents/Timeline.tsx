/**
 * @file A job's step timeline (decision 257): what the agent said it was doing at each step, the
 * commands it ran with their exit status and a scrubbed excerpt of their output, and the files it
 * changed. The queue copies it into Brain's export every 10 seconds while the job runs, so an open
 * timeline streams. Restricted jobs are never in that export; they need the root daemon and a
 * passkey, which is not built yet. View only.
 */
import type { QueueRun, QueueRunStep, QueueTask } from "../../api/types";
import { useLocalQueueRun } from "../../api/queries";
import { ApiError } from "../../api/client";
import { Sheet } from "../../components/Sheet";
import { clockTime } from "../../design/time";

/** Only these classes have timelines in the export. */
export const SHOWN = new Set<QueueTask["data_class"]>(["public", "internal"]);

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

/** "Step 12 of 60", or "Step 12" when the limit is unknown. */
export function stepLine(run: QueueRun): string {
  const n = lastStep(run);
  return run.step_limit ? `Step ${n} of ${run.step_limit}` : `Step ${n}`;
}

/** The latest `count` commands, newest last. */
export function latestCommands(run: QueueRun, count = 3) {
  return run.steps.flatMap((step) => step.commands).slice(-count);
}

/** "exit 0", "exit 1" or "did not run". */
const exitWord = (code: number | null) => (code === null ? "did not run" : `exit ${code}`);

/** One step: its reason, then each command with its exit status and output excerpt. */
function Step({ step }: { step: QueueRunStep }) {
  if (step.final) {
    return (
      <li className="timeline-step final">
        <span className="row-title">
          Finished · {step.exit_status ?? "no status"}
          {step.time && <span className="muted small"> · {clockTime(step.time)}</span>}
        </span>
        {step.files.length === 0 ? (
          <span className="muted small">No files changed.</span>
        ) : (
          <ul className="timeline-files small">
            {step.files.map((file) => (
              <li key={file.path}>
                <code>{file.path}</code>{" "}
                <span className="muted">
                  {file.added === null ? "binary" : `+${file.added} −${file.removed ?? 0}`}
                </span>
              </li>
            ))}
          </ul>
        )}
      </li>
    );
  }
  return (
    <li className="timeline-step">
      <span className="muted small">
        Step {step.step}
        {step.time && ` · ${clockTime(step.time)}`}
      </span>
      {step.reason && <p className="timeline-reason">{step.reason}</p>}
      {step.commands.map((command, index) => (
        <details key={index} className="timeline-command">
          <summary>
            <code>{commandLine(command.command) || "(empty command)"}</code>{" "}
            <span className={`small ${command.exit === 0 ? "muted" : "status-attention"}`}>
              {exitWord(command.exit)}
            </span>
          </summary>
          {command.excerpt ? (
            <pre className="timeline-output" tabIndex={0}>
              {command.excerpt}
            </pre>
          ) : (
            <p className="muted small">No output kept.</p>
          )}
        </details>
      ))}
      {step.approvals.map((approval, index) => (
        <span key={`a${index}`} className="small">
          Approval: {approval.action} · {approval.outcome}
        </span>
      ))}
    </li>
  );
}

/** The whole timeline, oldest step first. */
function TimelineBody({ run }: { run: QueueRun }) {
  return (
    <div className="stack">
      <p className="muted small">
        {run.running && <span className="live-dot" aria-hidden="true" />}
        {run.running ? "Running" : "Finished"} · attempt {run.attempt} · {stepLine(run)} ·{" "}
        {routeLine(run)}
      </p>
      {run.steps.length === 0 ? (
        <p className="list empty">No steps yet.</p>
      ) : (
        <ol className="timeline">
          {run.steps.map((step) => (
            <Step key={`${step.step}-${step.final}`} step={step} />
          ))}
        </ol>
      )}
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

/** The sheet's body: the timeline once it has loaded, else why there is none. */
function SheetBody({ task }: { task: QueueTask }) {
  const shown = SHOWN.has(task.data_class);
  const query = useLocalQueueRun(shown ? task.id : null, task.attempts);
  if (shown && query.data) return <TimelineBody run={query.data} />;
  if (shown && query.isLoading) return <p className="muted">Loading…</p>;
  return <Missing task={task} error={query.error} />;
}

/** The timeline sheet for one task's latest attempt; closed when `task` is null. */
export function TimelineSheet({ task, onClose }: { task: QueueTask | null; onClose: () => void }) {
  return (
    <Sheet open={task !== null} title={task?.title ?? "Timeline"} onClose={onClose}>
      {task && <SheetBody task={task} />}
    </Sheet>
  );
}
