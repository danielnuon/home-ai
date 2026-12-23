/**
 * @file Jobs: what the agents are doing now and what they finished (decision 257, on decision 230's
 * queue). The Live deck and the numbers come first, then the working jobs, what failed, what just
 * finished, what is next and the last day. Everything that looks pressable opens something.
 *
 * Read-only by design. The queue runs as the Owner and exports a copy of its state for Brain; this
 * page shows that copy and has no control that starts, stops or edits a job.
 */
import { useSearchParams } from "react-router-dom";
import { useLocalQueue } from "../api/queries";
import type { LocalQueueOverview } from "../api/types";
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
import { Working } from "./agents/Working";
import { ago, finished, upNext } from "./agents/words";

const JUST_FINISHED = 5;
const NEXT_UP = 3;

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
  return (
    <>
      <JobsDeck tasks={tasks} />
      <Numbers overview={overview} />
      <div className="jobs-columns">
        <div>
          <Section title="Working now">
            <Working tasks={tasks} waiting={next.length} />
          </Section>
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
