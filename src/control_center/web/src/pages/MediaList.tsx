/**
 * @file MediaList: shows the pending queue and past results as native sections.
 *
 * Purely presentational; receives active and history items from a parent.
 */
import type { ReactNode } from "react";

/** Status value from the contract's Literal union. */
type MediaStatus = "queued" | "running" | "done" | "failed" | "cancelled";

/** A single media item with the exact status union from the contract. */
export interface MediaItem {
  id: string;
  status: MediaStatus;
  width: number;
  height: number;
  created: string;
  started?: string | null;
  finished?: string | null;
}

/** Props for the MediaList presentational component. */
export interface MediaListProps {
  active: readonly MediaItem[];
  history: readonly MediaItem[];
}

/** Convert a status code to human words. */
function statusLabel(status: MediaStatus): string {
  const map: Record<MediaStatus, string> = {
    queued: "Queued",
    running: "Running",
    done: "Ready",
    failed: "Failed",
    cancelled: "Cancelled",
  };
  return map[status];
}

/** One row inside a section: id, status, dimensions, created time. */
function MediaRow({ item }: { item: MediaItem }): ReactNode {
  return (
    <div className="list-row">
      <span className="grow stack" style={{ ["--gap" as string]: "2px" }}>
        <span className="row-title">{item.id}</span>
        <span className="muted small">
          {statusLabel(item.status)} · {item.width}×{item.height} ·{" "}
          <time dateTime={item.created}>{item.created}</time>
        </span>
      </span>
      {item.status === "done" && <span className="small status-success">Ready</span>}
    </div>
  );
}

/** A section wrapper using the existing Section component pattern. */
function MediaSection({
  title,
  count,
  items,
}: {
  title: string;
  count: number;
  items: readonly MediaItem[];
}): ReactNode {
  return (
    <section className="stack" aria-label={title}>
      <div className="section-head">
        <h2>{title}</h2>
        <span className="muted small">{count}</span>
      </div>
      {items.length === 0 ? (
        <p className="list empty">Nothing yet.</p>
      ) : (
        <div className="list">
          {items.map((item) => (
            <MediaRow key={item.id} item={item} />
          ))}
        </div>
      )}
    </section>
  );
}

/** The MediaList presentational component. */
export function MediaList({ active, history }: MediaListProps): ReactNode {
  return (
    <div className="page stack">
      <MediaSection title="In progress" count={active.length} items={active} />
      <MediaSection title="Past images" count={history.length} items={history} />
    </div>
  );
}

export default MediaList;
