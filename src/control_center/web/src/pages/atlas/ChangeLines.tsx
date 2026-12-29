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
};

/** Renders one side (removed or added) of a note change. */
function Side({ label, lines, isEmpty, place }: SideProps): JSX.Element {
  return (
    <div>
      {place && (
        <p className="muted small">
          in: {place}
        </p>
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
  labels,
}: {
  note: NoteLines;
  labels?: readonly [string, string];
}): JSX.Element {
  const firstLabel = labels?.[0] ?? "Now";
  const secondLabel = labels?.[1] ?? "After";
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
        label={firstLabel}
        lines={note.removed}
        isEmpty={showNotSet}
        place={placeFrom}
      />
      <div className="at-after">
        <Side
          label={secondLabel}
          lines={note.added}
          isEmpty={false}
          place={placeTo}
        />
      </div>
    </div>
  );
}

export { lineWords };
