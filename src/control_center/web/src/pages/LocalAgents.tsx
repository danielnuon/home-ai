/**
 * @file Jobs: what the agents are doing now and what they finished (decision 257, on decision 230's
 * queue). The Live deck and the numbers come first, then the working jobs, what failed, what just
 * finished, what is next and the last day. Everything that looks pressable opens something.
 *
 * The queue runs as the Owner and exports a copy of its state for Brain. This page shows that copy
 * and has no control that starts, stops or edits a job. New work and the requests open the idea
 * chat, and show only once that page is open.
 */
import { Plus } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { useLocalQueue } from "../api/queries";
import type { LocalQueueOverview } from "../api/types";
import { useOpen } from "../components/BuildGate";
import { Page, Section } from "../components/Page";
import { QueryState } from "../components/QueryState";
import { RowList } from "../components/Rows";
import { ActivityChart } from "./agents/Activity";
import {
  failedRow,
  finishedRow,
  JobList,
  jobsFor,
  nextRow,
  SHOW_WORDS,
  SHOWS,
} from "./agents/JobLists";
import { JobsDeck } from "./agents/JobsDeck";
import { Numbers } from "./agents/Numbers";
import { TimelineSheet } from "./agents/Timeline";
import { ScheduledNow } from "./agents/ScheduledNow";
import { Working } from "./agents/Working";
import { ago, finished, upNext } from "./agents/words";
import { Requests } from "./ideas/Requests";

const JUST_FINISHED = 5;
const NEXT_UP = 3;
const REQUESTS_SHOWN = 4;

/** The agent count and what set it, or null when the report is stale or the reason is unknown. */
function workersInfo(overview: LocalQueueOverview): string | null {
  const workers = overview.workers;
  if (!workers) return null;
  if (overview.stale) return null;
  const reason = overview.workers_reason;
  const pinned = overview.workers_pinned;
  if (reason === "pinned" && pinned === true) {
    const label = "Manual";
    if (overview.workers_since) return `${workers} agent ${workers === 1 ? "slot" : "slots"} · ${label} · observed ${ago(overview.workers_since)}`;
    return `${workers} agent ${workers === 1 ? "slot" : "slots"} · ${label}`;
  }
  if (reason === "command_line" && pinned === true) {
    const label = "Command line";
    if (overview.workers_since) return `${workers} agent ${workers === 1 ? "slot" : "slots"} · ${label} · observed ${ago(overview.workers_since)}`;
    return `${workers} agent ${workers === 1 ? "slot" : "slots"} · ${label}`;
  }
  if (reason === "default" && pinned === false) {
    const label = "Default";
    if (overview.workers_since) return `${workers} agent ${workers === 1 ? "slot" : "slots"} · ${label} · observed ${ago(overview.workers_since)}`;
    return `${workers} agent ${workers === 1 ? "slot" : "slots"} · ${label}`;
  }
  if (overview.workers_since) {
    const since = new Date(overview.workers_since).getTime();
    if (Date.now() - since > 24 * 60 * 60 * 1000) return null;
  }
  return null;
}

/** The jobs that failed; the section is there only when one has. */
function Attention({ overview }: { overview: LocalQueueOverview }) {
  const failed = jobsFor("failed", overview);
  if (failed.length === 0) return null;
  return (
    <Section title="Needs a look" aside={`${failed.length}`}>
      <div className="needs-jobs">
        <RowList rows={failed.map(failedRow)} />
      </div>
    </Section>
  );
}

/** The page at a glance. */
function Glance({ overview }: { overview: LocalQueueOverview }) {
  const { tasks } = overview;
  const next = upNext(tasks);
  const ideas = useOpen("/idea-chats");
  return (
    <>
      <JobsDeck tasks={tasks} workers={overview.workers} />
      {(() => {
        const info = workersInfo(overview);
        return info ? <div className="card muted">{info}</div> : null;
      })()}
      <Numbers overview={overview} />
      {ideas && <Requests limit={REQUESTS_SHOWN} quiet />}
      <div className="jobs-columns">
        <div>
          <Section title="Working now">
            <Working tasks={tasks} waiting={next.length} />
          </Section>
          <ScheduledNow />
          <Attention overview={overview} />
          <Section
            title="Just finished"
            to={{ path: "/agents?show=finished", label: "All finished" }}
          >
            <RowList
              rows={finished(tasks).slice(0, JUST_FINISHED).map(finishedRow)}
              empty="Finished jobs show here."
            />
          </Section>
        </div>
        <div>
          <Section title="Up next" to={{ path: "/agents?show=next", label: `All ${next.length}` }}>
            <RowList
              rows={next.slice(0, NEXT_UP).map((task) => nextRow(task, tasks))}
              empty="Nothing is waiting."
            />
          </Section>
          {overview.activity.length > 0 && (
            <Section title="Last 24 hours">
              <ActivityChart activity={overview.activity} />
            </Section>
          )}
        </div>
      </div>
    </>
  );
}

/** Starts an idea chat, once that page is open. */
function NewWork({ hidden }: { hidden: boolean }) {
  const open = useOpen("/idea-chats");
  if (!open || hidden) return null;
  return (
    <Link to="/idea-chats" className="btn primary">
      <Plus size={16} aria-hidden="true" /> New work
    </Link>
  );
}

/** What the address asks for: one full list and hour, or the glance; and the open job. */
function useAsked() {
  const [params, setParams] = useSearchParams();
  const hour = params.get("hour");
  return {
    show: SHOWS.find((key) => key === params.get("show")) ?? null,
    hour: Number.isNaN(Date.parse(hour ?? "")) ? null : hour,
    job: params.get("job"),
    closeJob: () => {
      const to = new URLSearchParams(params);
      to.delete("job");
      setParams(to, { replace: true });
    },
  };
}

/** The Jobs page: the glance, or one full list named in `?show=`; `?job=` opens a timeline. */
export default function LocalAgents() {
  const query = useLocalQueue();
  const { show, hour, job, closeJob } = useAsked();
  return (
    <QueryState query={query}>
      {(overview) => (
        <Page
          title={show ? SHOW_WORDS[show] : "Jobs"}
          actions={<NewWork hidden={show !== null} />}
          subtitle={show ? undefined : <>What your agents are doing, and what they finished.</>}
        >
          {!overview.available && <p className="card muted">{overview.problem}</p>}
          {overview.stale && (
            <p className="card status-attention" role="status">
              ▲ No news from the agents since {ago(overview.updated)}. They may have stopped.
            </p>
          )}
          {overview.available && show && <JobList overview={overview} show={show} hour={hour} />}
          {overview.available && !show && <Glance overview={overview} />}
          <TimelineSheet
            task={overview.tasks.find((task) => task.id === job) ?? null}
            tasks={overview.tasks}
            onClose={closeJob}
          />
        </Page>
      )}
    </QueryState>
  );
}
