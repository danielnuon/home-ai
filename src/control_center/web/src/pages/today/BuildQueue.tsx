/**
 * @file Today's queue workload widget: how many tasks are open and done, plus the report time.
 */
import { useLocalQueue } from "../../api/queries";
import { ago } from "../agents/words";

/** Whether a value is a nonnegative safe integer. */
function isSafeNonnegativeInt(value: unknown): value is number {
  return (
    typeof value === "number" && Number.isSafeInteger(value) && value >= 0
  );
}

/** Validate the build_counts and return the state or null. */
function validateCounts(
  build_counts: Record<string, number> | null,
) {
  if (build_counts === null) return null;
  const done = build_counts["done"];
  const review = build_counts["review"];
  const running = build_counts["running"];
  const pending = build_counts["pending"];
  const blocked = build_counts["blocked"];
  if (!isSafeNonnegativeInt(done)) return null;
  if (!isSafeNonnegativeInt(review)) return null;
  if (!isSafeNonnegativeInt(running)) return null;
  if (!isSafeNonnegativeInt(pending)) return null;
  if (!isSafeNonnegativeInt(blocked)) return null;
  const open = review + running + pending + blocked;
  return { done, review, running, pending, blocked, open };
}

/** BuildQueue({ compact }) — queue workload summary widget. */
export function BuildQueue({ compact = false }: { compact?: boolean }) {
  const { data, isError, isLoading } = useLocalQueue();
  if (isError) return null;
  if (isLoading) return null;
  if (!data) return null;
  if (!data.available) return null;
  if (data.stale) return null;
  if (data.problem) return null;
  if (!data.updated) return null;
  if (typeof data.updated !== "string") return null;
  if (!Number.isFinite(Date.parse(data.updated))) return null;
  const counts = validateCounts(data.build_counts);
  if (counts === null) return null;
  return (
    <div className="stack" role="group" aria-label="Queue workload">
      <p className="muted small">
        Queue · {counts.open} open · {counts.done} done
      </p>
      <p className="muted small">
        Reported {ago(data.updated)}
      </p>
      {!compact && (
        <p className="muted small">
          {counts.review} in review · {counts.running} running ·{" "}
          {counts.pending} pending · {counts.blocked} blocked
        </p>
      )}
    </div>
  );
}
