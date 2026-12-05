/**
 * @file Global states shown on every page (spec 7.16, rule 6), each with its way out.
 *
 * One calm banner per state, never flashing (7.12, "Status"): stopped, away mode, a degraded mode,
 * quiet hours, or an update ready to install (decision 225).
 */
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { useAction } from "../api/actions";
import { send } from "../api/client";
import { usePlatform, useUpdates } from "../api/queries";
import { Reflow, ReflowItem } from "../components/Reflow";

/** One banner: what is going on, and its way out. */
function Banner({
  tone,
  children,
  action,
}: {
  tone: string;
  children: ReactNode;
  action: ReactNode;
}) {
  return (
    <div className={`banner ${tone}`} role="status">
      <span className="grow">{children}</span>
      {action}
    </div>
  );
}

/** A banner's way out that is another page. */
function GoTo({ to, label }: { to: string; label: string }) {
  return (
    <Link to={to} className="btn compact">
      {label}
    </Link>
  );
}

/** The global states assumed until the platform first answers: none, so no banner shows. */
const BEFORE_ANSWER = { stopped: false, away: false, degraded: [] as string[], quiet_hours: false };

/** "1 change" or "N changes". */
function changes(count: number): string {
  return count === 1 ? "1 change" : `${count} changes`;
}

/** The banners for whatever global states are active right now; each one slides in and out. */
export function Banners() {
  const { stopped, away, degraded, quiet_hours } = usePlatform().data ?? BEFORE_ANSWER;
  const update = useUpdates().data;
  const action = useAction({ refresh: ["platform"] });

  const resume = () => action.run((proof) => send("POST", "/platform/resume", undefined, proof));
  const leaveAway = () =>
    action.run((proof) => send("PUT", "/settings/away_mode", { value: "off" }, proof));
  const button = (label: string, onClick: () => void) => (
    <button type="button" className="btn compact" disabled={action.busy} onClick={onClick}>
      {label}
    </button>
  );

  // The list is mounted before the platform state arrives, so a banner that is already true on
  // the first answer (quiet hours at night, say) slides in like any other instead of appearing
  // in one frame: Reflow only animates items added after it mounted.
  return (
    <div className="banners">
      <Reflow>
        {stopped && (
          <ReflowItem key="stopped">
            <Banner tone="problem" action={button("Resume", resume)}>
              ■ Everything is stopped. Nothing runs or leaves the house until you resume.
            </Banner>
          </ReflowItem>
        )}
        {away && (
          <ReflowItem key="away">
            <Banner tone="attention" action={button("I'm back", leaveAway)}>
              ▲ Away mode. Pipelines are paused; reminders and backups keep running.
            </Banner>
          </ReflowItem>
        )}
        {degraded.map((mode) => (
          <ReflowItem key={mode}>
            <Banner tone="attention" action={<GoTo to="/system" label="See System" />}>
              ▲ {mode}
            </Banner>
          </ReflowItem>
        ))}
        {update?.available && !update.busy && (
          <ReflowItem key="update">
            <Banner tone="info" action={<GoTo to="/updates" label="See update" />}>
              ↑ Update ready:{" "}
              {update.available.version
                ? `Brain ${update.available.version}`
                : `${changes(update.available.changes.length)} to install`}
              .
            </Banner>
          </ReflowItem>
        )}
        {quiet_hours && (
          <ReflowItem key="quiet">
            <Banner tone="info" action={<GoTo to="/schedule" label="Schedule" />}>
              ◐ Quiet hours. Alerts are held until morning.
            </Banner>
          </ReflowItem>
        )}
      </Reflow>
    </div>
  );
}
