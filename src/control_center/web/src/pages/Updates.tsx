/**
 * @file Updates: install merged changes from Brain with a passkey (spec C18, 10.11; decision 225).
 *
 * The update watcher on the Mac lists what has merged to `main` since the installed release.
 * Install asks for confirmation, then the passkey; the passkey signs this exact release, the gate
 * signs it for the config applier, and the applier builds it beside the current release, restarts
 * only the services it touches, checks them and rolls back on a failure. A change to the desk's
 * own files shows the command to run there instead of Install.
 */
import { useState } from "react";
import { useAction } from "../api/actions";
import { approveUpdate } from "../api/passkey";
import { useUpdates } from "../api/queries";
import type { AvailableUpdate, InstallStatus } from "../api/types";
import { Page, Section } from "../components/Page";
import { QueryState } from "../components/QueryState";
import { Sheet } from "../components/Sheet";
import { clockTime } from "../design/time";

const STATE_WORDS: Record<InstallStatus["state"], { label: string; status: string }> = {
  queued: { label: "Approved", status: "working" },
  verifying: { label: "Checking", status: "working" },
  installing: { label: "Installing", status: "working" },
  installed: { label: "Installed", status: "ok" },
  rolled_back: { label: "Rolled back", status: "attention" },
  failed: { label: "Failed", status: "problem" },
  refused: { label: "Not installed", status: "attention" },
};

/** The latest install's progress or outcome. */
function LastInstall({ status }: { status: InstallStatus }) {
  const words = STATE_WORDS[status.state];
  return (
    <Section title="Latest install">
      <div className="card stack" role="status">
        <div className="row">
          <strong className="grow">{status.short}</strong>
          <span className={`small status-${words.status}`}>{words.label}</span>
        </div>
        <p>{status.message}</p>
        <p className="small muted">{clockTime(status.updated_at)}</p>
      </div>
    </Section>
  );
}

/** What installing restarts, in words. */
function restarts(update: AvailableUpdate): string {
  if (update.services.length === 0) return "Nothing needs a restart.";
  return `Restarts ${update.services.join(", ")}.`;
}

/** Why an update needs the desk, and the command to run there. */
function DeskOnly({ update }: { update: AvailableUpdate }) {
  return (
    <div className="stack">
      <p className="status-attention">This one needs the desk.</p>
      {update.desk_reasons.map((reason) => (
        <p key={reason} className="small">
          {reason}
        </p>
      ))}
      <p className="small">From deskadmin, after pulling the clone:</p>
      <code>{update.desk_command}</code>
    </div>
  );
}

/** The waiting update: what changed, what it restarts, and Install or the desk command. */
function Waiting({ update, busy }: { update: AvailableUpdate; busy: boolean }) {
  const [confirming, setConfirming] = useState(false);
  const install = useAction({ refresh: ["updates"], done: () => "Approved. Installing now." });
  const confirm = () => {
    setConfirming(false);
    void install.run(() => approveUpdate(update.commit));
  };
  return (
    <Section title="Update ready">
      <div className="card stack">
        <p>
          {update.behind === 1 ? "1 change" : `${update.behind} changes`} since the installed
          release, {update.files} files. {restarts(update)}
        </p>
        <ul className="list">
          {update.changes.map((change) => (
            <li key={change.commit} className="list-row">
              <span className="grow">{change.title}</span>
              {change.number !== null && <span className="small muted">#{change.number}</span>}
            </li>
          ))}
        </ul>
        {update.needs_desk ? (
          <DeskOnly update={update} />
        ) : (
          <button
            type="button"
            className="btn primary"
            disabled={busy || install.busy}
            onClick={() => setConfirming(true)}
          >
            Install
          </button>
        )}
      </div>
      <Sheet
        open={confirming}
        title={`Install ${update.short}?`}
        onClose={() => setConfirming(false)}
      >
        <div className="stack">
          <p>{restarts(update)} Brain may reconnect for a few seconds.</p>
          <p className="small muted">
            Your passkey approves this exact release. If a check fails afterwards, the previous
            release is put back.
          </p>
          <button type="button" className="btn primary" onClick={confirm}>
            Confirm with passkey
          </button>
        </div>
      </Sheet>
    </Section>
  );
}

/** The Updates page. */
export default function Updates() {
  const query = useUpdates();
  return (
    <QueryState query={query}>
      {(updates) => (
        <Page
          title="Updates"
          subtitle={
            updates.installed_short
              ? `Installed: ${updates.installed_short}`
              : "The installed release is not recorded yet."
          }
        >
          {updates.last_install && <LastInstall status={updates.last_install} />}
          {updates.available ? (
            <Waiting update={updates.available} busy={updates.busy} />
          ) : (
            <div className="card">
              <p>You're up to date.</p>
            </div>
          )}
          <p className="small muted">
            {updates.check_error ??
              (updates.checked_at
                ? `Last checked at ${clockTime(updates.checked_at)}.`
                : "The update watcher has not checked yet.")}
          </p>
        </Page>
      )}
    </QueryState>
  );
}
