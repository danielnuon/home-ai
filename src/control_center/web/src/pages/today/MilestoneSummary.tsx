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

  const className = compact ? "map-summary map-compact" : "map-summary";

  return (
    <div className={className}>
      <div
        className="map-ring"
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
      </div>
      {!compact && (
        <small className="muted">
          Each milestone counts once. Time per milestone varies.
        </small>
      )}
    </div>
  );
}
