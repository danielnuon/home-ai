/** @file Milestone summary ring showing progress percentage and remaining count. */
import { type Milestone, milestoneCounts } from "./milestones";

/** Milestone summary ring component props. */
export function MilestoneSummary({
  items,
  compact = false,
}: {
  items: readonly Milestone[];
  compact?: boolean;
}) {
  const { total, done, left, percent } = milestoneCounts(items);

  if (total === 0) return null;

  return (
    <div className="map-summary">
      <div
        className={compact ? "map-ring map-compact" : "map-ring"}
        role="progressbar"
        aria-label="Milestones done"
        aria-valuemin={0}
        aria-valuemax={total}
        aria-valuenow={done}
        aria-valuetext={`${done} of ${total} milestones done`}
        style={{ ["--map-percent" as string]: `${percent}%` }}
      >
        <span>
          <strong>{percent}%</strong>
        </span>
      </div>
      <div className="stack map-caption">
        <strong>{done} of {total} milestones done</strong>
        <small className="muted">{left} remaining</small>
        {!compact && (
          <small className="muted">
            Each milestone counts once. Time per milestone varies.
          </small>
        )}
      </div>
    </div>
  );
}
