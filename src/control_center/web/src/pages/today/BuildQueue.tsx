/**
 * @file Today's queue workload widget: how many tasks are open and done, plus the report time.
 */
import { useLocalQueue } from "../../api/queries";
import type { LocalQueueOverview } from "../../api/types";
import { QueryState } from "../../components/QueryState";
import { ago } from "../agents/words";

/** Whether a value is a nonnegative safe integer. */
function isSafeNonnegativeInt(value: unknown): value is number {
  return (
    typeof value === "number" && Number.isSafeInteger(value) && value >= 0
  );
}

/** BuildQueue overview with build_counts renamed from the schema counts. */
interface QueueOverview {
  available: boolean;
  problem: string | null;
  updated: string | null;
  stale: boolean;
  build_counts: Record<string, number> | null;
  loading: boolean;
  isError: boolean;
}

/** Validate the build_counts and return the state or null. */
function validateCounts(
  build_counts: Record<string, number> | null,
):
  | {
      done: number;
      review: number;
      running: number;
      pending: number;
      blocked: number;
      open: number;
    }
  | null {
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
  const query = useLocalQueue();
  return (
    <QueryState<LocalQueueOverview> query={query}>
      {(overview) => {
        const mapped: QueueOverview = {
          available: overview.available,
          problem: overview.problem,
          updated: overview.updated,
          stale: overview.stale,
          build_counts: overview.counts ?? null,
          loading: query.isLoading,
          isError: query.isError,
        };
        if (mapped.loading) return null;
        if (mapped.isError) return null;
        if (!mapped.available) return null;
        if (mapped.stale) return null;
        if (mapped.problem) return null;
        if (!mapped.updated) return null;
        if (typeof mapped.updated !== "string") return null;
        const updated = mapped.updated;
        const counts = validateCounts(mapped.build_counts);
        if (counts === null) return null;
        return (
          <div className="stack" aria-label="Queue workload">
            <p className="muted small">
              Queue · {counts.open} open · {counts.done} done
            </p>
            <p className="muted small">
              Reported {ago(updated)}
            </p>
            {!compact && (
              <p className="muted small">
                {counts.review} in review · {counts.running} running ·{" "}
                {counts.pending} pending · {counts.blocked} blocked
              </p>
            )}
          </div>
        );
      }}
    </QueryState>
  );
}

export default BuildQueue;
