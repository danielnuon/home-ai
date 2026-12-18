/**
 * @file Personas: who each persona is and what it may touch, from the persona files (decision
 * 258).
 *
 * Read-only by design: a persona changes only by editing its file at the desk.
 */
import { usePersonas } from "../api/queries";
import type { PersonaCard, PersonasOverview, Row } from "../api/types";
import { Page, Section } from "../components/Page";
import { QueryState } from "../components/QueryState";
import { RowList } from "../components/Rows";

/** Display names of the data classes. */
export const CLASS_LABELS: Record<PersonaCard["class_max"], string> = {
  public: "Public",
  internal: "Internal",
  restricted: "Restricted",
};

/** "REASON · up to Internal · 12 tools · burst" for a persona. */
export function personaLine(card: PersonaCard): string {
  const tools = card.grants.length === 1 ? "1 tool" : `${card.grants.length} tools`;
  const parts = [card.model_family, `up to ${CLASS_LABELS[card.class_max]}`, tools];
  if (card.burst) parts.push("burst");
  return parts.join(" · ");
}

/** One row per persona, linking to its page. */
export function personaRow(card: PersonaCard): Row {
  return {
    id: card.id,
    title: card.name,
    meta: personaLine(card),
    status: { status: "neutral", label: card.profile },
    href: `/personas/${encodeURIComponent(card.id)}`,
  };
}

/** The Personas page. */
export default function Personas() {
  const query = usePersonas();
  return (
    <QueryState query={query}>
      {(overview: PersonasOverview) => (
        <Page
          title="Personas"
          subtitle="Read-only. A persona changes only by editing its file at the desk."
        >
          {overview.unreadable.length > 0 && (
            <Section title="Files that don't load">
              <RowList
                rows={overview.unreadable.map((bad) => ({
                  id: bad.file,
                  title: bad.file,
                  meta: bad.reason,
                  status: { status: "attention", label: "Not loaded" },
                  href: null,
                }))}
                empty=""
              />
            </Section>
          )}
          <Section title="Personas" aside={`${overview.personas.length}`}>
            <RowList rows={overview.personas.map(personaRow)} empty="No persona files found." />
          </Section>
        </Page>
      )}
    </QueryState>
  );
}
