/**
 * @file The sheet behind every Finance figure: the rows it is computed from and how, with each
 * transaction's category (spec 7.2, Finance). Read-only: categories come from rules (decision 255).
 */
import { useFigureSources } from "../../api/queries";
import type { FigureSources, Principal, SourceRow } from "../../api/types";
import { QueryState } from "../../components/QueryState";
import { Sheet } from "../../components/Sheet";
import { useLast } from "../personal/shared";

/** Whole dollars as "$1,240", with a minus sign for money out. */
export const dollars = (amount: number) =>
  `${amount < 0 ? "−" : ""}$${Math.abs(amount).toLocaleString("en-US")}`;

/** One source row, with a transaction's category when it has one. */
function Row({ row }: { row: SourceRow }) {
  return (
    <li className="list-row source-row">
      <span className="grow stack" style={{ ["--gap" as string]: "2px" }}>
        <span className="row-title">{row.text}</span>
        <span className="muted small">
          {row.day} · {row.account}
          {row.category !== null && ` · ${row.category}`}
        </span>
      </span>
      <span className="mono small">{dollars(row.amount)}</span>
    </li>
  );
}

/** The formula, the total and the rows. */
function Body({ sources }: { sources: FigureSources }) {
  return (
    <div className="stack">
      <p className="muted small">{sources.formula}</p>
      <p className="row">
        <span className="grow">Total</span>
        <span className="mono">{dollars(sources.total)}</span>
      </p>
      <ul className="list">
        {sources.rows.map((row) => (
          <Row key={row.id} row={row} />
        ))}
      </ul>
    </div>
  );
}

/**
 * The sources sheet for the figure that is open, if any.
 *
 * @param props - The principal, the open figure's id and its name, and how to close.
 * @returns The sheet.
 */
export function SourcesSheet({
  principal,
  figure,
  onClose,
}: {
  principal: Principal;
  figure: { id: string; name: string } | null;
  onClose: () => void;
}) {
  const shown = useLast(figure);
  const query = useFigureSources(principal, shown?.id ?? null);
  return (
    <Sheet open={figure !== null} title={shown?.name ?? "Sources"} onClose={onClose}>
      {shown && (
        <QueryState
          query={query}
          unlockPath={`/finance/${principal}/sources/${encodeURIComponent(shown.id)}`}
        >
          {(sources) => <Body sources={sources} />}
        </QueryState>
      )}
    </Sheet>
  );
}
