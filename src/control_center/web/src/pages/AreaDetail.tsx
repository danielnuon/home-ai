/**
 * @file AreaDetail: one area opened, showing its projects and tasks in sections.
 *
 * Read-only by design. The vault is read-only in Brain except Quick notes.
 */
import { useParams } from "react-router-dom";
import { useArea } from "../api/queries";
import type { AreaDetail as Detail, Row, VaultItem } from "../api/types";
import { Page, Section } from "../components/Page";
import { QueryState } from "../components/QueryState";
import { RowList } from "../components/Rows";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "due 20 Dec" for an ISO date, read as a calendar date (no time zone shift). */
export function dueLabel(due: string | null): string {
  const match = due ? /^(\d{4})-(\d{2})-(\d{2})/.exec(due) : null;
  if (!match) return "";
  return `due ${Number(match[3])} ${MONTHS[Number(match[2]) - 1] ?? ""}`;
}

/** Build a row for a VaultItem: title, meta with detail and due date, link to the note. */
export function itemRow(item: VaultItem): Row {
  const parts: string[] = [];
  if (item.detail) parts.push(item.detail);
  const due = dueLabel(item.due);
  if (due) parts.push(due);
  const meta = parts.join(" · ");

  // Drop a #L<n> suffix from rel so the link points to the note, not the checklist line.
  const linkRel = item.rel.replace(/#L\d+$/, "");
  const href = `/notes/${item.cls}/${linkRel}`;

  return {
    id: `${item.cls}/${item.rel}`,
    title: item.title,
    meta,
    status: null,
    href,
  };
}

const SECTIONS = [
  ["overdue", "Overdue"],
  ["due_soon", "Due soon"],
  ["obligations", "Obligations"],
  ["waiting", "Waiting on others"],
  ["open_projects", "Open projects"],
] as const;

function Lists({ area }: { area: Detail }) {
  const shown = SECTIONS.filter(([key]) => area[key].length > 0);
  if (shown.length === 0) return <p className="list empty">Nothing open in this area.</p>;
  return (
    <>
      {shown.map(([key, title]) => (
        <Section key={key} title={title}>
          <RowList rows={area[key].map(itemRow)} />
        </Section>
      ))}
    </>
  );
}

/** One area opened: `/areas/<slug>`. */
export default function AreaDetail() {
  const { slug = "" } = useParams();
  const query = useArea(slug);
  return (
    <QueryState query={query} unlockPath={`/areas/${slug}`}>
      {(area) => (
        <Page title={area.name} subtitle="Read-only here; open a note to see it in full.">
          <Lists area={area} />
        </Page>
      )}
    </QueryState>
  );
}
