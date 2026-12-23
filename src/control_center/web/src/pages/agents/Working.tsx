/**
 * @file The jobs an agent is working on now, as the old Live page's cards (decision 125): what the
 * job is, who has it and who gets it next, and what the agent says it is doing with its speed. The
 * whole card opens the job; a face on it opens that agent.
 */
import { ChevronRight, Cloud, Search } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useLocalQueueRun } from "../../api/queries";
import type { QueueRun, QueueTask } from "../../api/types";
import { Avatar } from "../../components/Avatar";
import { type Agent, crew, jobLink, latestReason, SHOWN, titleOf } from "./words";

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
export function Doing({ task, run }: { task: QueueTask; run?: QueueRun }) {
  if (!SHOWN.has(task.data_class)) return <>Its steps stay on the Mac.</>;
  return <>{(run && latestReason(run)) || "Reading the task."}</>;
}

/** "41 tok/s", or nothing until the runner reports a speed. */
export function Speed({ run }: { run?: QueueRun }) {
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
 * Who has a build job now and who reviews it next; the link between them flows. The queue does not
 * know which of the two reviewers takes a job, so they share one icon: a cloud, since neither runs
 * on this Mac, with a magnifying glass in it.
 */
function Handoff({ from }: { from: Agent }) {
  return (
    <ol className="relay" aria-label="Who works on this job">
      <li className="relay-step">
        <Link to={`/personas/${from.id}`} className="relay-stop state-running">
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
          <span className="job-reviewer">
            <Cloud size={40} strokeWidth={1.25} aria-hidden="true" />
            <Search size={14} strokeWidth={2.25} aria-hidden="true" />
          </span>
          <span className="tiny">
            <span className="visually-hidden">Reviewed next by </span>Claude or Codex
          </span>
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

/** Every working job, or a line that says none is. */
export function Working({ tasks, waiting }: { tasks: QueueTask[]; waiting: number }) {
  const now = useNow();
  const running = tasks.filter((task) => task.state === "running");
  const agents = crew(tasks);
  if (running.length === 0) return <NothingRunning waiting={waiting} />;
  return (
    <div className="live-cards">
      {running.map((task) => (
        <WorkingCard key={task.id} task={task} agent={agents.get(task.id)} now={now} />
      ))}
    </div>
  );
}
