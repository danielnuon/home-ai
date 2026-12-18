/**
 * @file VaultSection: Today's "Due and waiting" from the vault, across the areas Brain may show.
 *
 * Quiet by design: while loading, on any error (an installed Brain answers 404 `not_built` until
 * the vault service exists) or with nothing due, it renders nothing, so Today never shows an
 * error panel for it.
 */
import { useVaultToday } from "../../api/queries";
import type { VaultItem } from "../../api/types";
import { Section } from "../../components/Page";
import { RowList } from "../../components/Rows";
import { itemRow } from "../AreaDetail";

function Group({ title, items }: { title: string; items: VaultItem[] }) {
  if (items.length === 0) return null;
  return (
    <div className="stack" role="group" aria-label={title}>
      <h3 className="small muted">{title}</h3>
      <RowList rows={items.map(itemRow)} />
    </div>
  );
}

/** Overdue, due soon and waiting items, or nothing at all. */
export function VaultSection() {
  const { data } = useVaultToday();
  if (!data) return null;
  if (data.overdue.length + data.due_soon.length + data.waiting.length === 0) return null;
  return (
    <Section title="Due and waiting" to={{ path: "/areas", label: "All areas" }}>
      <Group title="Overdue" items={data.overdue} />
      <Group title="Due soon" items={data.due_soon} />
      <Group title="Waiting on others" items={data.waiting} />
    </Section>
  );
}
