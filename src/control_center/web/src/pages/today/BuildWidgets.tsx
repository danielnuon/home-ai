/**
 * @file Today's temporary System build widget (decision 249): where the build stands, phase by
 * phase.
 *
 * To retire it once the system is built, delete this file and build.css (and its import in
 * styles.ts), the `build` entry in homeLayout.ts and its case in Today.tsx. Stored layouts drop the
 * unknown id on their own. GET /build-progress can go at the same time.
 */
import { useBuildProgress } from "../../api/queries";
import type { BuildPhase, BuildProgress } from "../../api/types";
import { Section } from "../../components/Page";
import { QueryState } from "../../components/QueryState";
import { useLayout } from "../../design/useLayout";
import { CompactCard } from "./Compact";
import { BuildQueue } from "./BuildQueue";
import { MilestoneSummary } from "./MilestoneSummary";
import { selectMilestones } from "./milestones";

/** Each phase state in words. */
const STATE_WORDS: Record<BuildPhase["state"], string> = {
  done: "done",
  building: "being built",
  waiting: "waiting",
  optional: "optional, not scheduled",
};

/** How far into its slices a phase is, 0 to 1; a done phase is full. */
export function share(phase: BuildPhase): number {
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
export function PhaseRail({ progress }: { progress: BuildProgress }) {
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
          <span
            className="phase-step"
            aria-hidden="true"
            data-unmeasured={
              phase.state === "building" && phase.slices_total === null ? "" : undefined
            }
          >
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
export function doneCount(progress: BuildProgress): { done: number; total: number } {
  const required = progress.phases.filter((phase) => phase.state !== "optional");
  return {
    done: required.filter((phase) => phase.state === "done").length,
    total: required.length,
  };
}

/** The phase in focus, in a line. */
export function Focus({ progress }: { progress: BuildProgress }) {
  const phase = progress.phases.find((each) => each.id === progress.focus.phase);
  return (
    <div className="stack build-focus" style={{ ["--gap" as string]: "var(--space-1)" }}>
      <span className="muted small">
        Phase {progress.focus.phase}, slice {progress.focus.slice}
      </span>
      <span className="row-title">{progress.focus.title}</span>
      {phase?.slices_total != null ? (
        <span className="muted small">
          {phase.slices_done} of {phase.slices_total} slices merged
        </span>
      ) : (
        <span className="muted small">In progress</span>
      )}
      <span className="muted tiny">Plan updated {progress.updated}</span>
    </div>
  );
}

/** The whole widget: the focus, the rail, what is next and the phases still being built. */
function BuildFull({ progress }: { progress: BuildProgress }) {
  const { done, total } = doneCount(progress);
  const building = progress.phases.filter((phase) => phase.state === "building");
  return (
    <Section
      title="System build"
      to={{
        path: "/build-progress",
        label: progress.roadmap?.milestones?.length
          ? "View milestones"
          : `${done} of ${total} phases done`,
      }}
    >
      <div className="card stack build-card">
        <Focus progress={progress} />
        {progress.roadmap?.milestones?.length ? (
          <MilestoneSummary
            compact={false}
            items={selectMilestones(progress.roadmap.milestones, "full")}
          />
        ) : (
          <PhaseRail progress={progress} />
        )}
        <BuildQueue />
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
        <span className="muted tiny">Shown until the system is built</span>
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
          <CompactCard
            title="System build"
            to="/build-progress"
            cue={
              progress.roadmap?.milestones?.length
                ? "View milestones"
                : `${done} of ${total} phases`
            }
          >
            <Focus progress={progress} />
            {progress.roadmap?.milestones?.length ? (
              <MilestoneSummary
                compact={true}
                items={selectMilestones(progress.roadmap.milestones, "full")}
              />
            ) : (
              <PhaseRail progress={progress} />
            )}
            <BuildQueue compact />
          </CompactCard>
        );
      }}
    </QueryState>
  );
}

/** The temporary System build widget, in its short form on a phone (decision 206). */
export function TemporaryWidget() {
  return <BuildWidget compact={useLayout() === "phone"} />;
}
