/**
 * @file System build: fresh task updates over the dated release plan.
 *
 * Opened from Today's temporary System build widget; retire it with the widget once the system
 * is built. Read-only: the data ships with each release in build_progress.json.
 */
import type { BuildPhase, BuildProgress, StatusLabel } from "../api/types";
import { useBuildProgress } from "../api/queries";
import { Page, Section } from "../components/Page";
import { QueryState } from "../components/QueryState";
import { StatusText } from "../design/status";
import { doneCount, Focus, PhaseRail, share } from "./today/BuildWidgets";
import { BuildQueue } from "./today/BuildQueue";
import { BuildMap } from "./today/BuildMap";

/** Each state as the status words on a phase's card. */
const STATE_LABEL: Record<BuildPhase["state"], StatusLabel> = {
  done: { status: "healthy", label: "Done" },
  building: { status: "in_progress", label: "Being built" },
  waiting: { status: "neutral", label: "Waiting" },
  optional: { status: "neutral", label: "Optional, not scheduled" },
};
const BUILDING_NOW: StatusLabel = { status: "in_progress", label: "Building now" };

const GROUPS: { state: BuildPhase["state"]; title: string }[] = [
  { state: "building", title: "Being built" },
  { state: "waiting", title: "Waiting on earlier phases" },
  { state: "done", title: "Done" },
  { state: "optional", title: "Optional, off by default" },
];

/** One phase: what it builds, how far it is and what is left. */
function PhaseCard({ phase, focus }: { phase: BuildPhase; focus: boolean }) {
  return (
    <article
      className={`card stack phase-card${focus ? " focus" : ""}`}
      aria-label={`Phase ${phase.id}`}
    >
      <div className="row wrap">
        <span className="row-title grow">
          <span className="mono muted">{phase.id}</span> {phase.name}
        </span>
        <StatusText value={focus ? BUILDING_NOW : STATE_LABEL[phase.state]} className="small" />
      </div>
      <p className="small">{phase.about}</p>
      {phase.slices_total !== null && (
        <div className="stack" style={{ ["--gap" as string]: "var(--space-1)" }}>
          <span className="progress" aria-hidden="true">
            <span style={{ transform: `scaleX(${share(phase)})` }} />
          </span>
          <span className="muted small">
            {phase.slices_done} of {phase.slices_total} slices merged
          </span>
        </div>
      )}
      {phase.note && <p className="muted small">{phase.note}</p>}
    </article>
  );
}

/** The phases, grouped by state, the focus first. */
function Phases({ progress }: { progress: BuildProgress }) {
  const { done, total } = doneCount(progress);
  const focus = (
    <div className="card stack build-card">
      <Focus progress={progress} />
      {progress.focus.note && <p className="muted small">{progress.focus.note}</p>}
      {!progress.roadmap && <PhaseRail progress={progress} />}
      {!progress.roadmap && (
        <span className="muted small">
          {done} of {total} required phases done
        </span>
      )}
      <BuildQueue />
    </div>
  );
  return (
    <>
      {progress.roadmap ? <BuildMap roadmap={progress.roadmap} context={focus} /> : focus}
      {progress.next.length > 0 && (
        <Section title="Next steps">
          <ul className="build-list small">
            {progress.next.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </Section>
      )}
      {GROUPS.map(({ state, title }) => {
        const phases = progress.phases.filter((phase) => phase.state === state);
        if (phases.length === 0) return null;
        const focusFirst = [...phases].sort(
          (a, b) => Number(b.id === progress.focus.phase) - Number(a.id === progress.focus.phase),
        );
        return (
          <Section key={state} title={title}>
            <div className="phase-grid">
              {focusFirst.map((phase) => (
                <PhaseCard key={phase.id} phase={phase} focus={phase.id === progress.focus.phase} />
              ))}
            </div>
          </Section>
        );
      })}
    </>
  );
}

/** The page. */
export default function SystemBuild() {
  return (
    <Page title="System build" subtitle="Where the build stands and what remains">
      <QueryState query={useBuildProgress()}>
        {(progress) => <Phases progress={progress} />}
      </QueryState>
    </Page>
  );
}
