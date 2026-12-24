/**
 * @file The Live widget on Today (decision 126), on real jobs: the same deck as the top of Jobs,
 * then who is doing what, each row opening its job.
 */
import { ChevronRight } from "lucide-react";
import { Link } from "react-router-dom";
import { useLocalQueue, useLocalQueueRun } from "../../api/queries";
import type { LocalQueueOverview, QueueTask } from "../../api/types";
import { Avatar } from "../../components/Avatar";
import { QueryState } from "../../components/QueryState";
import { JobsDeck } from "./JobsDeck";
import { Doing, NothingRunning, Speed } from "./Working";
import { ago, type Agent, crew, jobLink, SHOWN, titleOf } from "./words";

/** One working job: its agent, what the agent last said, and how fast it writes. */
function Line({ task, agent }: { task: QueueTask; agent?: Agent }) {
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
      <Speed run={run} />
    </Link>
  );
}

/** The deck and its rows, or why there is nothing to show. */
function Body({ overview }: { overview: LocalQueueOverview }) {
  const running = overview.tasks.filter((task) => task.state === "running");
  const waiting = overview.counts.pending ?? 0;
  const agents = crew(overview.tasks);
  if (!overview.available) return <p className="muted small">{overview.problem}</p>;
  return (
    <>
      {overview.stale && (
        <p className="small status-attention" role="status">
          ▲ No news from the agents since {ago(overview.updated)}
        </p>
      )}
      <JobsDeck tasks={overview.tasks} workers={overview.workers} />
      {running.length === 0 ? (
        <NothingRunning waiting={waiting} />
      ) : (
        <div className="list">
          {running.map((task) => (
            <Line key={task.id} task={task} agent={agents.get(task.id)} />
          ))}
        </div>
      )}
    </>
  );
}

/** Today's Live widget; its heading opens Jobs. */
export function LiveWidget() {
  return (
    <QueryState query={useLocalQueue()}>
      {(overview) => (
        <section className="card stack field-card" aria-label="Live">
          <Link to="/agents" className="section-head section-link">
            <h2>Live</h2>
            <span className="section-cue">
              {overview.counts.running ?? 0} working
              {(overview.counts.pending ?? 0) > 0 && ` · ${overview.counts.pending} waiting`}
              <ChevronRight size={16} aria-hidden="true" />
            </span>
          </Link>
          <Body overview={overview} />
        </section>
      )}
    </QueryState>
  );
}
