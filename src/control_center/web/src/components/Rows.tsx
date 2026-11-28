/**
 * @file Lists of rows and tiles of metrics: the two shapes most status pages are made of.
 */
import { ChevronRight } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import type { Metric, Row, RowGroup } from "../api/types";
import { AnimatePresence, m } from "../design/motion";
import { useStaleStatus } from "../design/stale";
import { StatusText } from "../design/status";
import { Section } from "./Page";
import { Reflow, ReflowItem, Swap } from "./Reflow";
import { Sparkline } from "./Sparkline";

/** One row: title and detail on the left, status (and a chevron when it links) on the right. */
function RowItem({ row, trailing }: { row: Row; trailing?: ReactNode }) {
  const body = (
    <>
      <span className="grow stack" style={{ ["--gap" as string]: "2px" }}>
        <span className="row-title">{row.title}</span>
        {row.meta && <span className="muted small">{row.meta}</span>}
      </span>
      {row.status && <StatusText value={row.status} className="small" />}
      {trailing}
      {row.href && <ChevronRight size={16} className="muted" aria-hidden="true" />}
    </>
  );
  return row.href ? (
    <Link to={row.href} className="list-row">
      {body}
    </Link>
  ) : (
    <div className="list-row">{body}</div>
  );
}

/** A plain list of rows, with a message when it is empty. */
export function RowList({ rows, empty = "Nothing here yet." }: { rows: Row[]; empty?: string }) {
  return (
    <Swap id={rows.length === 0 ? "empty" : "rows"} className="stack">
      {rows.length === 0 ? (
        <p className="list empty">{empty}</p>
      ) : (
        <div className="list">
          <Reflow>
            {rows.map((row) => (
              <ReflowItem key={row.id}>
                <RowItem row={row} />
              </ReflowItem>
            ))}
          </Reflow>
        </div>
      )}
    </Swap>
  );
}

/** Titled groups of rows, as on Connections and Docs. */
export function RowGroups({ groups }: { groups: RowGroup[] }) {
  return (
    <>
      {groups.map((group) => (
        <Section key={group.name} title={group.name} aside={group.note}>
          <RowList rows={group.rows} />
        </Section>
      ))}
    </>
  );
}

/** A new reading rolls up into place and the old one rolls away above it (decision 129). */
const ROLL = {
  initial: { opacity: 0, y: 8 },
  animate: { opacity: 1, y: 0 },
  exit: { opacity: 0, y: -8 },
  transition: { duration: 0.32, ease: [0.2, 0.8, 0.2, 1] },
} as const;

/** One stat tile, greyed with "Stale" once its sample is 3 minutes old (spec 7.3). */
function MetricTile({ metric }: { metric: Metric }) {
  const stale = useStaleStatus(metric.sampled_at);
  const status = stale ?? metric.status;
  return (
    <div className={`card tile${stale ? " stale" : ""}`}>
      <span className="muted small">{metric.name}</span>
      <span className="row">
        <span className="tile-value grow">
          <AnimatePresence initial={false} mode="popLayout">
            <m.span key={metric.value} className="tile-value-now" {...ROLL}>
              {metric.value}
            </m.span>
          </AnimatePresence>
        </span>
        <Sparkline values={metric.spark} live={Boolean(metric.sampled_at) && !stale} />
      </span>
      {status && <StatusText value={status} className="small" />}
    </div>
  );
}

/** Stat tiles with a sparkline beside each value (spec 7.12, "Icons and charts"). */
export function MetricTiles({ metrics }: { metrics: Metric[] }) {
  return (
    <div className="grid-tiles">
      {metrics.map((metric) => (
        <MetricTile key={metric.name} metric={metric} />
      ))}
    </div>
  );
}
