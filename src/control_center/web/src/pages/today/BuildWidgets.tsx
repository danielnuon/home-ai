/**
 * @file Today's two temporary widgets while the system is being built (decision 249): where the
 * build stands, phase by phase, and what the local coding agents are doing now.
 *
 * To retire them once the system is built, delete this file and build.css (and its import in
 * styles.ts), the `build` and `agents` entries in homeLayout.ts and their cases in Today.tsx.
 * Stored layouts drop the unknown ids on their own. The Local agents page and GET /build-progress
 * can go at the same time.
 */
import { useBuildProgress, useLocalQueue } from "../../api/queries";
import type { BuildPhase, BuildProgress, LocalQueueOverview } from "../../api/types";
import { Section } from "../../components/Page";
import { QueryState } from "../../components/QueryState";
import { StatusText } from "../../design/status";
import { useLayout } from "../../design/useLayout";
import { ago } from "../LocalAgents";
import { LiveRuns, QueueBar } from "../agents/Visuals";
import { CompactCard } from "./Compact";
import type { WidgetId } from "./homeLayout";

const STATE_WORDS: Record<BuildPhase["state"], string> = {
  done: "done",
  building: "being built",
  waiting: "waiting",
  optional: "optional, not scheduled",
};

/** How far into its slices a phase is, 0 to 1; a done phase is full. */
function share(phase: BuildPhase): number {
  if (phase.state === "done") return 1;
  if (!phase.slices_total) return 0;
  return (phase.slices_done ?? 0) / phase.slices_total;
}

/** One phase's words, for screen readers and the tooltip. */
function phaseWords(phase: BuildPhase): string {
  const slices =
    phase.slices_total !== null ? `, ${phase.slices_done} of ${phase.slices_total} slices` : "";
  return `Phase ${phase.id} ${phase.name}: ${STATE_WORDS[phase.state]}${slices}`;
}

/** Every phase as one step on a rail, filled by its slices, the phase in focus ringed. */
function PhaseRail({ progress }: { progress: BuildProgress }) {
  return (
    <ol
      className="phase-rail"
      aria-label="Build phases"
      style={{ ["--phases" as string]: progress.phases.length }}
    >
      {progress.phases.map((phase) => (
        <li
          key={phase.id}
          className={`phase phase-${phase.state}${phase.id === progress.focus.phase ? " focus" : ""}`}
          title={phaseWords(phase)}
        >
          <span className="phase-step" aria-hidden="true">
            <span style={{ transform: `scaleY(${share(phase)})` }} />
          </span>
          <span className="phase-id" aria-hidden="true">
            {phase.id}
          </span>
          <span className="visually-hidden">{phaseWords(phase)}</span>
        </li>
      ))}
    </ol>
  );
}

/** The required phases done, of all the required ones (optional phases are left out). */
function doneCount(progress: BuildProgress): { done: number; total: number } {
  const required = progress.phases.filter((phase) => phase.state !== "optional");
  return {
    done: required.filter((phase) => phase.state === "done").length,
    total: required.length,
  };
}

/** The phase in focus, in a line. */
function Focus({ progress }: { progress: BuildProgress }) {
  const phase = progress.phases.find((each) => each.id === progress.focus.phase);
  return (
    <div className="stack build-focus" style={{ ["--gap" as string]: "var(--space-1)" }}>
      <span className="muted small">
        <span className="live-dot" aria-hidden="true" />
        Now · Phase {progress.focus.phase}, slice {progress.focus.slice}
      </span>
      <span className="row-title">{progress.focus.title}</span>
      {phase?.slices_total != null && (
        <span className="muted small">
          {phase.slices_done} of {phase.slices_total} slices merged
        </span>
      )}
    </div>
  );
}

/** The whole widget: the focus, the rail, what is next and the phases still being built. */
function BuildFull({ progress }: { progress: BuildProgress }) {
  const { done, total } = doneCount(progress);
  const building = progress.phases.filter((phase) => phase.state === "building");
  return (
    <Section title="System build" aside={`${done} of ${total} phases done`}>
      <div className="card stack build-card">
        <Focus progress={progress} />
        <PhaseRail progress={progress} />
        <div className="build-columns">
          <div className="stack" style={{ ["--gap" as string]: "var(--space-1)" }}>
            <span className="muted small">Next</span>
            <ul className="build-list small">
              {progress.next.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </div>
          <div className="stack" style={{ ["--gap" as string]: "var(--space-1)" }}>
            <span className="muted small">Being built</span>
            <ul className="build-list small">
              {building.map((phase) => (
                <li key={phase.id} title={phase.note}>
                  {phase.id} {phase.name}
                  {phase.slices_total !== null && (
                    <span className="muted">
                      {" "}
                      · {phase.slices_done}/{phase.slices_total}
                    </span>
                  )}
                </li>
              ))}
            </ul>
          </div>
        </div>
        <span className="muted tiny">
          Shown until the system is built · updated {progress.updated}
        </span>
      </div>
    </Section>
  );
}

/** Where the build stands. On a phone, the focus and the rail only. */
function BuildWidget({ compact }: { compact: boolean }) {
  return (
    <QueryState query={useBuildProgress()}>
      {(progress) => {
        if (!compact) return <BuildFull progress={progress} />;
        const { done, total } = doneCount(progress);
        return (
          <section className="card stack compact-widget" aria-label="System build">
            <div className="section-head">
              <h2>System build</h2>
              <span className="section-cue">
                {done} of {total} phases
              </span>
            </div>
            <Focus progress={progress} />
            <PhaseRail progress={progress} />
          </section>
        );
      }}
    </QueryState>
  );
}

/** "Live" or "Not reporting", with when the queue last reported. */
function QueueLive({ overview }: { overview: LocalQueueOverview }) {
  return (
    <span className="muted small">
      <span className={`live-dot${overview.stale ? " stale" : ""}`} aria-hidden="true" />
      {overview.stale ? "Not reporting" : "Live"} · reported {ago(overview.updated)}
    </span>
  );
}

/** The counts that need a look: running, ready for review, failed, queued. */
function QueueCounts({ overview }: { overview: LocalQueueOverview }) {
  const n = (state: string) => overview.counts[state] ?? 0;
  const counts = [
    { label: "Running", count: n("running"), tone: "status-in_progress" },
    { label: "Review", count: n("review"), tone: "status-healthy" },
    { label: "Failed", count: n("blocked"), tone: "status-problem" },
    { label: "Queued", count: n("pending"), tone: "status-neutral" },
  ];
  return (
    <div className="compact-counts">
      {counts.map((item) => (
        <span key={item.label} className="compact-count">
          <span className={`tile-value ${item.count ? item.tone : "muted"}`}>{item.count}</span>
          <span className="tiny muted">{item.label}</span>
        </span>
      ))}
    </div>
  );
}

/** The local agents: live state, counts, the queue bar and each running agent's clock. */
function AgentsWidget({ compact }: { compact: boolean }) {
  return (
    <QueryState query={useLocalQueue()}>
      {(overview) => {
        if (!overview.available) {
          return (
            <CompactCard title="Local agents" to="/agents" cue="Open">
              <StatusText
                value={{ status: "neutral", label: overview.problem ?? "No report yet" }}
              />
            </CompactCard>
          );
        }
        if (compact) {
          return (
            <CompactCard title="Local agents" to="/agents" cue={<QueueLive overview={overview} />}>
              <QueueCounts overview={overview} />
            </CompactCard>
          );
        }
        return (
          <Section title="Local agents" to={{ path: "/agents", label: "All tasks" }}>
            <div className="card stack">
              <QueueLive overview={overview} />
              <QueueCounts overview={overview} />
              <QueueBar counts={overview.counts} bare />
            </div>
            <LiveRuns tasks={overview.tasks} />
          </Section>
        );
      }}
    </QueryState>
  );
}

/** A temporary build widget, in its short form on a phone (decision 206). */
export function TemporaryWidget({ id }: { id: WidgetId }) {
  const compact = useLayout() === "phone";
  return id === "build" ? <BuildWidget compact={compact} /> : <AgentsWidget compact={compact} />;
}
