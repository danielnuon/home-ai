/** @file Renders complete before and after lines for one note proposal. */

import type { NoteLines } from "../../api/types";
import { lineWords, placeWords } from "./lineWords";
import "./atlas.css";

/** Props for rendering one side (removed or added) of a note change. */
type SideProps = {
  label: string;
  lines: string[];
  isEmpty: boolean;
  place?: string;
  after?: boolean;
};

/** Renders one side (removed or added) of a note change. */
function Side({ label, lines, isEmpty, place, after }: SideProps) {
  if (!isEmpty && lines.length === 0 && !place) {
    return null;
  }
  return (
    <div className={after ? "at-after" : undefined}>
      {place && (
        <p className="muted small">in: {place}</p>
      )}
      <p className="muted small">{label}</p>
      {isEmpty ? (
        <p>Not set</p>
      ) : (
        lines.map((line, i) => <p key={i}>{lineWords(line)}</p>)
      )}
    </div>
  );
}

/**
 * Renders complete before and after lines for one note proposal.
 *
 * @param note - The note change data.
 * @param labels - The two labels for removed and added sections.
 */
export function ChangeLines({
  note,
  labels = ["Now", "After"],
}: {
  note: NoteLines;
  labels?: readonly [string, string];
}) {
  const isMoved = note.change === "moved";
  const placeFrom = isMoved ? placeWords(note.came_from) : undefined;
  const placeTo = isMoved ? placeWords(note.rel) : undefined;
  const removedEmpty = note.removed.length === 0;
  const addedEmpty = note.added.length === 0;
  const showNotSet =
    (note.change === "changed" || note.change === "moved") &&
    removedEmpty &&
    !addedEmpty;

  return (
    <div className="card stack at-diff">
      <p className="row-title">{note.note}</p>
      <Side
        label={labels[0]}
        lines={note.removed}
        isEmpty={showNotSet}
        place={placeFrom}
      />
      <Side
        label={labels[1]}
        lines={note.added}
        isEmpty={false}
        place={placeTo}
        after
      />
    </div>
  );
}

export { lineWords };
