/**
 * @file Areas: one card per area from the vault's rollups.
 *
 * Read-only by design. The vault is read-only in Brain except Quick notes.
 */
import { useAreas } from "../api/queries";
import type { AreaCard, AreasOverview, Row, StatusLabel } from "../api/types";
import { Page, Section } from "../components/Page";
import { QueryState } from "../components/QueryState";
import { RowList } from "../components/Rows";

/** Build the muted line under an area: "2 open · 1 overdue · 1 due soon · 1 waiting". */
export function areaLine(card: AreaCard): string {
  const parts: string[] = [];
  if (card.open_projects > 0) parts.push(`${card.open_projects} open`);
  if (card.overdue > 0) parts.push(`${card.overdue} overdue`);
  if (card.due_soon > 0) parts.push(`${card.due_soon} due soon`);
  if (card.waiting > 0) parts.push(`${card.waiting} waiting`);
  if (card.obligations > 0) parts.push(`${card.obligations} coming due`);
  return parts.length > 0 ? parts.join(" · ") : "Nothing open";
}

/** The status label for an area card. */
function areaStatus(card: AreaCard): StatusLabel {
  if (card.overdue > 0) return { status: "problem", label: "Overdue" };
  const clsMap: Record<AreaCard["cls"], string> = {
    public: "Public",
    internal: "Internal",
    restricted: "Restricted",
  };
  return { status: "neutral", label: clsMap[card.cls] };
}

/** One row for an area card, linking to the area. */
function areaRow(card: AreaCard): Row {
  return {
    id: card.slug,
    title: card.name,
    meta: card.locked ? "Opens with your passkey" : areaLine(card),
    status: areaStatus(card),
    href: `/areas/${encodeURIComponent(card.slug)}`,
  };
}

/** The list of area cards. */
function AreaList({ areas }: { areas: AreaCard[] }) {
  const rows = areas.map(areaRow);
  return <RowList rows={rows} empty="No areas yet." />;
}

/** The Areas page. */
export default function Areas() {
  const query = useAreas();
  return (
    <QueryState query={query}>
      {(overview: AreasOverview) => (
        <Page
          title="Areas"
          subtitle="Your vault, by area. Read-only here; edit notes in your editor."
        >
          {overview.problems > 0 && (
            <p className="card status-attention" role="status">
              {overview.problems} notes have front matter Brain can&apos;t read; they are left out
              until fixed.
            </p>
          )}
          <Section title="Areas">
            <AreaList areas={overview.areas} />
          </Section>
        </Page>
      )}
    </QueryState>
  );
}
