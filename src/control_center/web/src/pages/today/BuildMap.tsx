/**
 * @file Build Map: a scoped view of milestones with a scope switcher and a remaining filter.
 *
 * The Owner switches between full and first scope, and can hide done milestones.
 */
import { useState } from "react";

import type { BuildProgress } from "../../api/types";
import { Segmented } from "../../components/Controls";
import { FilterBar } from "../../components/FilterMenu";
import { Swap } from "../../components/Reflow";
import { ago } from "../agents/words";

import {
  milestoneCounts,
  milestoneGroups,
  MILESTONE_LABELS,
  selectMilestones,
} from "./milestones";
import type { Milestone } from "./milestones";
import { MilestoneGroup } from "./MilestoneGroup";
import { MilestoneSummary } from "./MilestoneSummary";

type BuildScope = "full" | "first";

interface BuildMapProps {
  roadmap: NonNullable<BuildProgress["roadmap"]>;
}

/** The map legend showing state counts for the selected rows. */
function MapLegend({ items }: { items: Milestone[] }) {
  const counts = milestoneCounts(items);
  const states = Object.keys(counts) as (keyof typeof counts)[];
  return (
    <div className="map-legend">
      {states.map((state) => (
        <span key={state} className="map-key small">
          <span className="map-dot" data-state={state} aria-hidden />
          {MILESTONE_LABELS[state]} {counts[state]}
        </span>
      ))}
    </div>
  );
}

/** Build Map component for the Owner to switch scopes and filter remaining milestones. */
export function BuildMap({ roadmap }: BuildMapProps) {
  const [scope, setScope] = useState<BuildScope>("full");
  const [remaining, setRemaining] = useState(false);

  const selected = selectMilestones(roadmap.milestones, scope);
  const laterRows = roadmap.milestones.filter((m) => m.scope === "later");

  return (
    <div className="stack">
      <div className="controls">
        <Segmented
          label="Build scope"
          value={scope}
          options={[
            { value: "full", label: "Full build" },
            { value: "first", label: "First version" },
          ]}
          onChange={setScope}
        />
        <FilterBar>
          <button
            type="button"
            className="btn compact filter-button"
            aria-pressed={remaining}
            onClick={() => setRemaining((r) => !r)}
          >
            Remaining only
          </button>
        </FilterBar>
      </div>
      <Swap id={scope}>
        <div className="card stack">
          <MilestoneSummary items={selected} />
          <MapLegend items={selected} />
          {milestoneGroups(selected).map(([title, items]) => (
            <MilestoneGroup
              key={title}
              title={title}
              items={items}
              remaining={remaining}
            />
          ))}
          {remaining &&
            milestoneGroups(selected).every(([, items]) =>
              items.every((m) => m.state === "done"),
            ) && (
              <p className="muted small">
                All milestones in this view are done.
              </p>
            )}
          {scope === "full" && (
            <MilestoneGroup
              title="Later and optional"
              items={laterRows}
              remaining={remaining}
            />
          )}
        </div>
      </Swap>
      {roadmap.reported ? (
        <p className="muted tiny">
          Queue updated {ago(roadmap.reported)}
        </p>
      ) : (
        <p className="muted tiny">Plan only · no fresh queue report</p>
      )}
      <p className="muted tiny">
        {scope === "full"
          ? "Includes the first version and scheduled extensions."
          : "Everyday essentials only."}
      </p>
    </div>
  );
}
