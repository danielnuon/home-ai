/**
 * @file The jobs an agent is working on now, as the old Live page's cards (decision 125): what the
 * job is, who has it and who gets it next, and what the agent says it is doing with its speed. The
 * whole card opens the job; a face on it opens that agent.
 */
import { ChevronRight } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useLocalQueueRun } from "../../api/queries";
import type { QueueRun, QueueTask } from "../../api/types";
import { Avatar } from "../../components/Avatar";
import {
  type Agent,
  crew,
  FEW,
  jobLink,
  latestReason,
  overdueFirst,
  SHOWN,
  titleOf,
} from "./words";

/** The current time, every ten seconds while mounted: the cards count in minutes. */
function useNow(): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 10_000);
    return () => clearInterval(timer);
  }, []);
  return now;
}

/** "Just started", "4 min" or "1 h 12 min" since `from`. */
function elapsed(from: string | null, now: number): string {
  const minutes = from ? Math.floor((now - Date.parse(from)) / 60_000) : 0;
  if (minutes < 1) return "Just started";
  if (minutes < 60) return `${minutes} min`;
  return `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
}

/** What a working job's agent last said, or why there is nothing to show. */
function Doing({ task, run }: { task: QueueTask; run?: QueueRun }) {
  if (!SHOWN.has(task.data_class)) return <>Its steps stay on the Mac.</>;
  return <>{(run && latestReason(run)) || "Reading the task."}</>;
}

/** "41 tok/s", or nothing until the runner reports a speed. */
function Speed({ run }: { run?: QueueRun }) {
  if (run?.tokens_per_second == null) return null;
  return <span className="small mono">{Math.round(run.tokens_per_second)} tok/s</span>;
}

/** Said in place of the working jobs when there are none. */
export function NothingRunning({ waiting }: { waiting: number }) {
  return (
    <p className="list empty">
      Nothing is running.{waiting > 0 && ` ${waiting} waiting to start.`}
    </p>
  );
}

/**
 * A cloud with a magnifying glass in it, drawn on the faces' own 48-unit grid: as tall as a head,
 * on the same baseline, and the same on both sides, so it balances the face across from it.
 */
function CloudReviewer() {
  return (
    <svg className="job-reviewer" viewBox="0 0 48 48" width="36" height="36" aria-hidden="true">
      <g fill="currentColor">
        <circle cx="24" cy="24.5" r="11.5" />
        <circle cx="13.5" cy="33" r="10" />
        <circle cx="34.5" cy="33" r="10" />
        <rect x="13.5" y="28" width="21" height="15" />
      </g>
      <g className="job-reviewer-mark">
        <circle cx="22.75" cy="28.75" r="5.25" />
        <path d="M26.6 32.6l4.4 4.4" />
      </g>
    </svg>
  );
}

/**
 * Who has a build job now and who reviews it next; the link between them flows. The queue does not
 * know which of the two reviewers takes a job, so they share one icon: a cloud, since neither runs
 * on this Mac, with a magnifying glass in it.
 */
function Handoff({ from }: { from: Agent }) {
  return (
    <ol className="relay" aria-label="Who works on this job">
      <li className="relay-step">
        <Link to={from.page} className="relay-stop state-running">
          <Avatar
            department={from.department}
            state="generating"
            name={from.name}
            size={36}
            peek={false}
          />
          <span className="tiny">{from.name}</span>
        </Link>
      </li>
      <li className="relay-step">
        <span className="relay-link live" aria-hidden="true" />
        <Link to="/agents?show=review" className="relay-stop">
          <CloudReviewer />
          <span className="tiny">Cloud reviewer</span>
        </Link>
      </li>
    </ol>
  );
}

/** A card's title, how long it has run and its state; pressing anywhere on the card is this link. */
function CardHead({
  task,
  agent,
  run,
  now,
}: {
  task: QueueTask;
  agent: Agent;
  run?: QueueRun;
  now: number;
}) {
  const step = run?.steps.reduce((top, s) => Math.max(top, s.step), 0) ?? 0;
  const everyday = task.job !== "code";
  return (
    <Link to={jobLink(task)} className="live-card-head job-card-open">
      {everyday && (
        <Avatar
          department={agent.department}
          state="generating"
          name={agent.name}
          size={32}
          peek={false}
        />
      )}
      <span className="grow stack" style={{ ["--gap" as string]: "2px" }}>
        <span className="row-title job-lines">{titleOf(task)}</span>
        <span className="muted small">
          {elapsed(task.started, now)}
          {step > 0 && ` · step ${step}`}
          {everyday && ` · ${agent.name}`}
        </span>
      </span>
      <span className={`state-pill state-${task.overdue ? "waiting" : "running"}`}>
        {task.overdue ? "taking long" : "running"}
      </span>
      <ChevronRight size={18} className="muted" aria-hidden="true" />
    </Link>
  );
}

/** One working job as a card. */
function WorkingCard({ task, agent, now }: { task: QueueTask; agent?: Agent; now: number }) {
  const { data: run } = useLocalQueueRun(
    SHOWN.has(task.data_class) ? task.id : null,
    task.attempts,
  );
  if (!agent) return null;
  return (
    <article className="card live-card job-card" aria-label={titleOf(task)}>
      <CardHead task={task} agent={agent} run={run} now={now} />
      {task.job === "code" && <Handoff from={agent} />}
      <div className="live-now">
        <span className="live-now-label tiny">
          <span>{agent.name}</span>
          <Speed run={run} />
        </span>
        <span className="mono small job-lines job-lines-3">
          <Doing task={task} run={run} />
          <span className="cursor" aria-hidden="true">
            ▍
          </span>
        </span>
      </div>
    </article>
  );
}

/** One working job: its agent, what the agent last said, and its speed, or that it is taking long. */
export function WorkingRow({ task, agent }: { task: QueueTask; agent?: Agent }) {
  const { data: run } = useLocalQueueRun(
    SHOWN.has(task.data_class) ? task.id : null,
    task.attempts,
  );
  if (!agent) return null;
  return (
    <Link to={jobLink(task)} className="list-row">
      <Avatar
        department={agent.department}
        state="generating"
        name={agent.name}
        size={32}
        rate={run?.tokens_per_second}
        peek={false}
      />
      <span className="grow stack" style={{ ["--gap" as string]: "2px" }}>
        <span className="row-title job-lines job-lines-3">
          {agent.name} · {titleOf(task)}
        </span>
        <span className="muted small job-lines">
          <Doing task={task} run={run} />
        </span>
      </span>
      {task.overdue ? (
        <span className="state-pill state-waiting">taking long</span>
      ) : (
        <Speed run={run} />
      )}
    </Link>
  );
}

/** Every working job, as cards while there are few and as rows past that, or a line that says none is. */
export function Working({ tasks, waiting }: { tasks: QueueTask[]; waiting: number }) {
  const now = useNow();
  const running = tasks.filter((task) => task.state === "running");
  const agents = crew(tasks);
  if (running.length === 0) return <NothingRunning waiting={waiting} />;
  if (running.length > FEW) {
    return (
      <div className="list">
        {overdueFirst(running).map((task) => (
          <WorkingRow key={task.id} task={task} agent={agents.get(task.id)} />
        ))}
      </div>
    );
  }
  return (
    <div className="live-cards">
      {running.map((task) => (
        <WorkingCard key={task.id} task={task} agent={agents.get(task.id)} now={now} />
      ))}
    </div>
  );
}
