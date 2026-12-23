/**
 * @file The lists on Quick notes: notes still to file, and drafts to review. Each row opens its note.
 */
import { useAreas, useVaultRecent } from "../../api/queries";
import type { RecentNote } from "../../api/types";
import { useOpen } from "../../components/BuildGate";
import { Section } from "../../components/Page";
import { QueryState } from "../../components/QueryState";
import { RowList } from "../../components/Rows";
import { countWords, noteLink, noteMeta } from "./words";

interface ListProps {
  folder: "captures" | "drafts";
  title: string;
  /** What one row is, for the count: "note" or "draft". */
  one: string;
  empty: string;
}

function RecentList({ folder, title, one, empty }: ListProps) {
  const recent = useVaultRecent(folder, true);
  const areas = useAreas().data?.areas;
  const row = (note: RecentNote) => ({
    id: noteLink(note),
    title: note.title,
    meta: noteMeta(note, areas),
    status: null,
    href: noteLink(note),
  });
  const count = recent.data?.notes.length ?? 0;
  return (
    <Section title={title} aside={count > 0 ? countWords(count, one) : undefined}>
      <QueryState query={recent}>
        {({ notes }) => <RowList rows={notes.map(row)} empty={empty} />}
      </QueryState>
    </Section>
  );
}

/** Both lists, once the installed Brain can read them. */
export function RecentNotes() {
  const open = useOpen("/vault-recent");
  const canFile = useOpen("/capture/file");
  if (!open) return null;
  return (
    <>
      <RecentList
        folder="captures"
        title={canFile ? "To file" : "Newest notes"}
        one="note"
        empty={canFile ? "Nothing to file." : "Nothing saved yet."}
      />
      <RecentList folder="drafts" title="Drafts to review" one="draft" empty="No drafts yet." />
    </>
  );
}
