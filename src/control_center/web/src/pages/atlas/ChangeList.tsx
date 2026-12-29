/** @file ChangeList: renders each approved change as a row with time and state, opening detail in a Sheet. */
import { useCallback, useState } from "react";
import type { AtlasChange } from "../../api/types";
import { Sheet } from "../../components/Sheet";
import { ChangeDetail } from "./ChangeDetail";
import { changeTime } from "./changeTime";
import "./atlas.css";

interface ChangeListProps {
  changes: readonly AtlasChange[];
}

/** Change list: one row per change with time and state, opening detail in a Sheet. */
export function ChangeList({ changes }: ChangeListProps): JSX.Element {
  const [selectedChange, setSelectedChange] = useState<string | null>(null);

  const current = changes.find((c) => c.change === selectedChange) ?? null;

  const open = useCallback(
    (changeId: string) => {
      setSelectedChange(changeId);
    },
    [],
  );

  const close = useCallback(() => {
    setSelectedChange(null);
  }, []);

  return (
    <>
      <ul className="list">
        {changes.map((change) => {
          const label = changeTime(change.at);
          return (
            <li key={change.id}>
              <button
                type="button"
                className="list-row at-row"
                onClick={() => open(change.change)}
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
            </li>
          );
        })}
      </ul>
      <Sheet
        open={current !== null}
        title={current ? current.title : ""}
        onClose={close}
      >
        {current && (
          <ChangeDetail key={current.change} entry={current} onClose={close} />
        )}
      </Sheet>
    </>
  );
}
