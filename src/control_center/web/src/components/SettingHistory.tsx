/**
 * @file A setting's default, its change history and the one-step revert (spec 7.9: "Every change
 * is audited, shown with its history, and revertible in one step").
 *
 * Reverting goes through the gate like any change, so reverting to a looser value still asks for
 * the passkey. A change Brain predicted shows what it predicted beside what was measured once the
 * change had run for 7 days (spec 7.18).
 */
import { useState } from "react";
import { useSettingOutcomes } from "../api/queries";
import { displayValue, useChangeSetting } from "../api/settings";
import type { Setting } from "../api/types";
import { m } from "../design/motion";
import { Reflow, REFLOW, ReflowItem, Reveal, Swap } from "./Reflow";
import { Sheet } from "./Sheet";

const VIA = { brain: "in Brain", discord: "in Discord", desk: "at the desk" } as const;

/** "Oct 25, 14:05" in the Owner's locale. */
function when(at: string): string {
  return new Date(at).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/** Predicted versus actual for each change Brain made a prediction for. */
function Outcomes({ setting }: { setting: Setting }) {
  const outcomes = useSettingOutcomes(setting.key, true).data?.outcomes ?? [];
  return (
    <Reflow>
      {outcomes.map((outcome) => (
        <ReflowItem key={outcome.at}>
          <div className="card stack">
            <p className="small">
              <span className="row-title">{outcome.change}</span>{" "}
              <span className="muted">· {outcome.note}</span>
            </p>
            <dl className="list facts">
              {outcome.lines.map((line) => (
                <div key={line.name} className="list-row small">
                  <dt className="grow">{line.name}</dt>
                  <dd className="muted">
                    Predicted {line.predicted} ·{" "}
                    {line.actual ? `actual ${line.actual}` : "not yet measured"}
                  </dd>
                </div>
              ))}
            </dl>
          </div>
        </ReflowItem>
      ))}
    </Reflow>
  );
}

/** The sheet's contents: the default, every change newest first, and Revert. */
function HistoryBody({ setting, onDone }: { setting: Setting; onDone: () => void }) {
  const latest = setting.history[0];
  const { revert, busy } = useChangeSetting(setting);
  const revertAndClose = async () => {
    if (await revert()) onDone();
  };
  return (
    <div className="stack">
      <p className="muted small">Default: {displayValue(setting, setting.default)}</p>
      <ol className="list">
        <Reflow>
          {setting.history.map((change) => (
            <m.li key={change.at} className="list-row" {...REFLOW}>
              <span className="grow">
                {displayValue(setting, change.old)} → {displayValue(setting, change.new)}
              </span>
              <span className="muted small">
                {when(change.at)} · {VIA[change.via]}
              </span>
            </m.li>
          ))}
        </Reflow>
      </ol>
      <Outcomes setting={setting} />
      {latest && (
        <button type="button" className="btn" disabled={busy} onClick={() => void revertAndClose()}>
          Revert to {displayValue(setting, latest.old)}
        </button>
      )}
    </div>
  );
}

/** "Default: off" and, once the setting has changed, a History button that opens the sheet. */
export function SettingHistory({ setting }: { setting: Setting }) {
  const [open, setOpen] = useState(false);
  const isDefault = setting.value === setting.default;
  return (
    <span className="row setting-history">
      <Swap id={isDefault ? "default" : "changed"} className="muted tiny" inline>
        {isDefault ? "At default" : `Default: ${displayValue(setting, setting.default)}`}
      </Swap>
      <Reveal when={setting.history.length > 0} inline>
        <button type="button" className="btn ghost compact" onClick={() => setOpen(true)}>
          History
        </button>
      </Reveal>
      <Sheet open={open} title={setting.label} onClose={() => setOpen(false)}>
        <HistoryBody setting={setting} onDone={() => setOpen(false)} />
      </Sheet>
    </span>
  );
}
