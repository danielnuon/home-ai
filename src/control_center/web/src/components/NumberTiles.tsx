/** @file A named row of four numbers; each is a tile that opens what it counts. */
import { Link } from "react-router-dom";

/** One number. */
export interface NumberCell {
  /** The address it opens. */
  to: string;
  label: string;
  value: string;
  unit?: string;
  /** A status class for its color. */
  tone?: string;
}

/** The row under its name. */
export function NumberTiles({ name, cells }: { name: string; cells: NumberCell[] }) {
  return (
    <div className="jobs-number-row">
      <span className="muted small">{name}</span>
      <div>
        {cells.map((cell) => (
          <Link key={cell.label} to={cell.to}>
            <span className={`jobs-number ${cell.tone ?? ""}`}>
              {cell.value}
              {cell.unit && (
                <>
                  {" "}
                  <small>{cell.unit}</small>
                </>
              )}
            </span>{" "}
            <span className="muted jobs-number-name">{cell.label}</span>
          </Link>
        ))}
      </div>
    </div>
  );
}
