/** @file ChangeList: renders each approved change as a row with time and state, opening detail in a Sheet. */
import { useState } from "react";
import type { AtlasChange } from "../../api/types";
import { Sheet } from "../../components/Sheet";
import { ChangeDetail } from "./ChangeDetail";
import { changeTime } from "./changeTime";
import "./atlas.css";

interface ChangeListProps {
  changes: readonly AtlasChange[];
}

/** Change list: one row per change with time and state, opening detail in a Sheet. */
export function ChangeList({ changes }: ChangeListProps) {
  const [selectedChange, setSelectedChange] = useState<string | null>(null);

  const current = changes.find((c) => c.change === selectedChange) ?? null;

  return (
    <>
      <div className="list">
        {changes.map((change) => {
          const label = changeTime(change.at);
          return (
            <button
              key={change.id}
              type="button"
              className="list-row at-row"
              onClick={() => setSelectedChange(change.change)}
            >
              <span>{change.title}</span>
              <span className="muted small">
                {label}
                {change.state === "undone" ? " · undone" : ""}
                {change.edited && change.state !== "undone"
                  ? " · you edited this note since"
                  : ""}
              </span>
            </button>
          );
        })}
      </div>
      <Sheet
        open={current !== null}
        title={current ? current.title : ""}
        onClose={() => setSelectedChange(null)}
      >
        {current && (
          <ChangeDetail key={current.change} entry={current} onClose={() => setSelectedChange(null)} />
        )}
      </Sheet>
    </>
  );
}
