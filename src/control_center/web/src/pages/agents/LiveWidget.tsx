/**
 * @file The Live widget on Today (decision 126), on real jobs: the same deck as the top of Jobs,
 * then who is doing what, each row opening its job.
 */
import { ChevronRight } from "lucide-react";
import { Link } from "react-router-dom";
import { useLocalQueue } from "../../api/queries";
import type { LocalQueueOverview } from "../../api/types";
import { QueryState } from "../../components/QueryState";
import { JobsDeck } from "./JobsDeck";
import { NothingRunning, WorkingRow } from "./Working";
import { ago, crew, FEW, overdueFirst, upNext } from "./words";

/** The deck and its rows, or why there is nothing to show. */
function Body({ overview }: { overview: LocalQueueOverview }) {
  const running = overview.tasks.filter((task) => task.state === "running");
  const waiting = upNext(overview.tasks).length;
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
          {overdueFirst(running)
            .slice(0, FEW)
            .map((task) => (
              <WorkingRow key={task.id} task={task} agent={agents.get(task.id)} />
            ))}
          {running.length > FEW && (
            <Link to="/agents?show=working" className="list-row">
              <span className="grow">{running.length - FEW} more working</span>
              <ChevronRight size={18} className="muted" aria-hidden="true" />
            </Link>
          )}
        </div>
      )}
    </>
  );
}

/** Today's Live widget; its heading opens Jobs. */
export function LiveWidget() {
  return (
    <QueryState query={useLocalQueue()}>
      {(overview) => {
        const waiting = upNext(overview.tasks).length;
        return (
          <section className="card stack field-card" aria-label="Live">
            <Link to="/agents" className="section-head section-link">
              <h2>Live</h2>
              <span className="section-cue">
                {overview.counts.running ?? 0} working
                {waiting > 0 && ` · ${waiting} waiting`}
                <ChevronRight size={16} aria-hidden="true" />
              </span>
            </Link>
            <Body overview={overview} />
          </section>
        );
      }}
    </QueryState>
  );
}
