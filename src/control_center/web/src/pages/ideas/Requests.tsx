/**
 * @file "Your requests": every idea and what became of it, on Jobs and beside the idea chat.
 */
import { ChevronRight } from "lucide-react";
import { Link } from "react-router-dom";
import { useIdeas, useRequests } from "../../api/queries";
import { Section } from "../../components/Page";
import { StatusText } from "../../design/status";
import { ideaLink, METER_PARTS, workRows, type WorkRow } from "./words";

/** How far a request is, as small parts; decoration, because the row says it in words. */
function Meter({ row }: { row: WorkRow }) {
  const { at } = row;
  if (at === null) return null;
  const now = row.needs ? "you" : "now";
  return (
    <span className="idea-meter" aria-hidden="true">
      {Array.from({ length: METER_PARTS }, (_, i) => (
        <i key={i} data-s={i < at ? "done" : i === at ? now : ""} />
      ))}
    </span>
  );
}

function RequestLine({ row, current }: { row: WorkRow; current: boolean }) {
  return (
    <Link to={ideaLink(row.id)} className="list-row" aria-current={current ? "page" : undefined}>
      <span className="grow stack" style={{ ["--gap" as string]: "2px" }}>
        <span className="row-title idea-row-title">{row.title}</span>
        <span className="muted small">{row.now}</span>
        <Meter row={row} />
      </span>
      {row.needs && (
        <StatusText value={{ status: "attention", label: row.needs }} className="small" />
      )}
      <ChevronRight size={16} className="muted" aria-hidden="true" />
    </Link>
  );
}

/**
 * The list with its heading. `limit` shortens it to the first rows, with the rest one press away.
 * With no rows it says so, or shows nothing when `quiet`.
 */
export function Requests({
  current,
  limit,
  quiet = false,
}: {
  current?: string;
  limit?: number;
  quiet?: boolean;
}) {
  const rows = workRows(useIdeas().data, useRequests().data);
  const waiting = rows.filter((row) => row.needs).length;
  if (rows.length === 0 && quiet) return null;
  const more = limit !== undefined && rows.length > limit;
  return (
    <Section
      title="Your requests"
      aside={waiting > 0 ? `${waiting} ${waiting === 1 ? "needs" : "need"} you` : undefined}
      to={more ? { path: "/idea-chats", label: `All ${rows.length}` } : undefined}
    >
      <div className="list">
        {rows.length === 0 && <p className="empty">Ideas you start show here.</p>}
        {rows.slice(0, limit).map((row) => (
          <RequestLine key={row.id} row={row} current={row.id === current} />
        ))}
      </div>
    </Section>
  );
}
