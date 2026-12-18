/**
 * @file VaultSection: today's vault showing overdue, due soon, and waiting items.
 *
 * Read-only by design. The vault is read-only in Brain except Capture.
 */
import { useVaultToday } from "../../api/queries";
import { Section } from "../../components/Page";
import { RowList } from "../../components/Rows";
import { itemRow } from "../AreaDetail";

/** The VaultSection component. */
export function VaultSection() {
  const query = useVaultToday();

  if (query.isLoading || query.isError) {
    return null;
  }

  const data = query.data;
  if (!data) {
    return null;
  }

  if (
    data.overdue.length === 0 &&
    data.due_soon.length === 0 &&
    data.waiting.length === 0
  ) {
    return null;
  }

  return (
    <Section
      title="Due and waiting"
      to={{ path: "/areas", label: "All areas" }}
    >
      {data.overdue.length > 0 && (
        <RowList rows={data.overdue.map(itemRow)} empty="Nothing overdue." />
      )}
      {data.due_soon.length > 0 && (
        <RowList rows={data.due_soon.map(itemRow)} empty="Nothing due soon." />
      )}
      {data.waiting.length > 0 && (
        <RowList
          rows={data.waiting.map(itemRow)}
          empty="Nothing waiting on others."
        />
      )}
    </Section>
  );
}

export default VaultSection;
