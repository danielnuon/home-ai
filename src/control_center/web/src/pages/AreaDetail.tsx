/**
 * @file AreaDetail: one area opened, showing its projects and tasks in sections.
 *
 * Read-only by design. The vault is read-only in Brain except Capture.
 */
import { useArea } from "../api/queries";
import type { Row, VaultItem } from "../api/types";
import { Page, Section } from "../components/Page";
import { QueryState } from "../components/QueryState";
import { RowList } from "../components/Rows";
import { useParams } from "react-router-dom";

/** Format a date string as "due 20 Dec". */
function dueLabel(due: string | null): string {
  if (!due) return "";
  const d = new Date(due);
  const day = d.getDate();
  const months = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
  ];
  return `due ${day} ${months[d.getMonth()]}`;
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

/** The AreaDetail page. */
export default function AreaDetail() {
  const { slug = "" } = useParams();
  const query = useArea(slug);

  return (
    <QueryState query={query}>
      {(data) => (
        <Page title={data.name}>
          {data.overdue.length === 0 &&
            data.due_soon.length === 0 &&
            data.obligations.length === 0 &&
            data.waiting.length === 0 &&
            data.open_projects.length === 0 ? (
            <p className="list empty">Nothing open in this area.</p>
          ) : (
            <>
              {data.overdue.length > 0 && (
                <Section title="Overdue">
                  <RowList rows={data.overdue.map(itemRow)} />
                </Section>
              )}
              {data.due_soon.length > 0 && (
                <Section title="Due soon">
                  <RowList rows={data.due_soon.map(itemRow)} />
                </Section>
              )}
              {data.obligations.length > 0 && (
                <Section title="Obligations">
                  <RowList rows={data.obligations.map(itemRow)} />
                </Section>
              )}
              {data.waiting.length > 0 && (
                <Section title="Waiting on others">
                  <RowList rows={data.waiting.map(itemRow)} />
                </Section>
              )}
              {data.open_projects.length > 0 && (
                <Section title="Open projects">
                  <RowList rows={data.open_projects.map(itemRow)} />
                </Section>
              )}
            </>
          )}
        </Page>
      )}
    </QueryState>
  );
}
