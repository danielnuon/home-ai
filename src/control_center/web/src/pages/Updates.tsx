/**
 * @file Updates: install merged changes from Brain with a passkey (spec C18, 10.11; decision 225).
 *
 * The update watcher on the Mac offers the newest release that passed CI, by version (`2026.12.3`,
 * decision 228), with each version's notes since the installed one.
 * Install asks for confirmation, then the passkey; the passkey signs this exact release, the gate
 * signs it for the config applier, and the applier builds it beside the current release, restarts
 * only the services it touches, checks them and rolls back on a failure. A change to the desk's
 * own files shows the command to run there instead of Install.
 */
import { useState } from "react";
import { useAction } from "../api/actions";
import { approveUpdate } from "../api/passkey";
import { useUpdates } from "../api/queries";
import type { AvailableUpdate, InstallProgress, InstallStatus, ReleaseVersion } from "../api/types";
import type { UpdatesOverview } from "../api/types";
import { Page, Section } from "../components/Page";
import { QueryState } from "../components/QueryState";
import { Reveal } from "../components/Reflow";
import { Sheet } from "../components/Sheet";
import { clockTime } from "../design/time";
import { useToast } from "../components/Toasts";

const STATE_WORDS: Record<InstallStatus["state"], { label: string; status: string }> = {
  queued: { label: "Approved", status: "working" },
  verifying: { label: "Checking", status: "working" },
  installing: { label: "Installing", status: "working" },
  installed: { label: "Installed", status: "ok" },
  rolled_back: { label: "Rolled back", status: "attention" },
  failed: { label: "Failed", status: "problem" },
  refused: { label: "Not installed", status: "attention" },
};

const MARK = { done: "✓", running: "●", waiting: "○" } as const;
const WORD = { done: "done", running: "now", waiting: "to do" } as const;
const STAGE = { done: "stage-done", running: "stage-current", waiting: "stage-todo" } as const;

/**
 * A running install's progress (decision 228): a bar, "Step 2 of 5", and each step marked
 * done, now or to do, the same ✓ ● ○ as a pipeline's stage rail.
 */
function Progress({ progress }: { progress: InstallProgress }) {
  const share = progress.step / progress.total;
  return (
    <div className="stack" style={{ ["--gap" as string]: "var(--space-2)" }}>
      <div
        className="progress"
        role="progressbar"
        aria-label="Install progress"
        aria-valuemin={0}
        aria-valuemax={progress.total}
        aria-valuenow={progress.step}
        aria-valuetext={`Step ${progress.step} of ${progress.total}: ${progress.current}`}
      >
        <span style={{ transform: `scaleX(${share})` }} />
      </div>
      <p className="small">
        Step {progress.step} of {progress.total}: {progress.current}
      </p>
      {progress.steps.length > 0 && (
        <ol className="install-steps">
          {progress.steps.map((step) => (
            <li key={step.label} className={STAGE[step.state]}>
              <span aria-hidden="true">{MARK[step.state]}</span> {step.label}
              <span className="visually-hidden">, {WORD[step.state]}</span>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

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
        {/* Progress arrives once the installer starts, so it rises in rather than appearing. */}
        <Reveal when={status.progress != null}>
          {status.progress && <Progress progress={status.progress} />}
        </Reveal>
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
  const toast = useToast();
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(update.desk_command);
      toast({ message: "Copied" });
    } catch {
      toast({
        message: "Couldn't copy here. Select the command and copy it.",
        tone: "problem",
      });
    }
  };
  if (!update.desk_command) {
    return (
      <div className="stack">
        <p className="status-attention">This one needs the desk.</p>
        <p className="small">Desk instructions are not available for this release.</p>
        {update.desk_reasons.map((reason) => (
          <p key={reason} className="small">
            {reason}
          </p>
        ))}
      </div>
    );
  }
  return (
    <div className="stack">
      <p className="status-attention">This one needs the desk.</p>
      <p className="small">Paste one line in Terminal as {update.desk_account}.</p>
      <p className="small">
        Type yes only if the installer shows {update.commit.slice(0, 12)} without -dirty.
      </p>
      <button type="button" className="btn compact" onClick={copy}>
        Copy commands
      </button>
      <code style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
        {update.desk_command}
      </code>
      <p className="small">{update.desk_recovery}</p>
      {update.desk_reasons.map((reason) => (
        <p key={reason} className="small">
          {reason}
        </p>
      ))}
    </div>
  );
}

/**
 * One version's notes. The release workflow writes them in a small, fixed Markdown: a bold line
 * is a warning, `### ` starts a group and `- ` is one change.
 */
function Notes({ release }: { release: ReleaseVersion }) {
  const lines = release.notes.split("\n").filter((line) => line.trim());
  return (
    <div className="stack" style={{ ["--gap" as string]: "var(--space-1)" }}>
      <strong>{release.version}</strong>
      {lines.map((line, index) => {
        const key = `${index}:${line}`;
        if (line.startsWith("### "))
          return (
            <p key={key} className="small muted">
              {line.slice(4)}
            </p>
          );
        if (line.startsWith("- ")) return <p key={key}>{line.slice(2)}</p>;
        if (line.startsWith("**") && line.endsWith("**"))
          return (
            <p key={key} className="status-attention">
              {line.slice(2, -2)}
            </p>
          );
        return <p key={key}>{line}</p>;
      })}
    </div>
  );
}

/** What changed: each version's notes, or the merged pull requests before versions existed. */
function WhatChanged({ update }: { update: AvailableUpdate }) {
  if (update.versions.length > 0)
    return (
      <div className="stack">
        {update.versions.map((release) => (
          <Notes key={release.version} release={release} />
        ))}
      </div>
    );
  return (
    <ul className="list">
      {update.changes.map((change) => (
        <li key={change.commit} className="list-row">
          <span className="grow">{change.title}</span>
          {change.number !== null && <span className="small muted">#{change.number}</span>}
        </li>
      ))}
    </ul>
  );
}

/** Factory-merged items with their risk and audit status. */
function FactoryReviews({ update }: { update: AvailableUpdate }) {
  const items = update.factory_items;
  if (!items || items.length === 0) return null;
  return (
    <div className="stack">
      <h3 className="small muted">Local factory changes</h3>
      <ul className="list">
        {items.map((item) => (
          <li key={`${item.item}:${item.commit}`} className="list-row">
            <span className="grow">
              {item.item}
              <br />
              <span className="small muted">
                {item.audited
                  ? "Merged by the local factory. Also audited by Claude."
                  : "Merged by the local factory. Reviewed by the local reviewer only."}
              </span>
            </span>
            <span className="small muted">
              {item.risk} {item.commit.slice(0, 7)}
            </span>
          </li>
        ))}
      </ul>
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
    <Section title={update.version ? `Update ready: ${update.version}` : "Update ready"}>
      <div className="card stack">
        {update.needs_desk && <DeskOnly update={update} />}
        <p>
          {update.behind === 1 ? "1 change" : `${update.behind} changes`} since the installed
          release, {update.files} files. {restarts(update)}
        </p>
        <FactoryReviews update={update} />
        <WhatChanged update={update} />
        <p className="small muted">Commit {update.short}</p>
        {!update.needs_desk && (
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
        title={`Install ${update.version ?? update.short}?`}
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

/** Return the last checked time or watcher error as a short string. */
function lastChecked(updates: UpdatesOverview): string {
  return (
    updates.check_error ??
    (updates.checked_at
      ? `Last checked at ${clockTime(updates.checked_at)}.`
      : "The update watcher has not checked yet.")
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
              ? `Installed: ${updates.installed_version ?? updates.installed_short}`
              : "The installed release is not recorded yet."
          }
        >
          {updates.available && updates.available.needs_desk && (
            <Waiting update={updates.available} busy={updates.busy} />
          )}
          {updates.last_install && <LastInstall status={updates.last_install} />}
          {updates.available && !updates.available.needs_desk && (
            <Waiting update={updates.available} busy={updates.busy} />
          )}
          {!updates.available && (
            <div className="card">
              <p>You're up to date.</p>
            </div>
          )}
          <p className="small muted">{lastChecked(updates)}</p>
        </Page>
      )}
    </QueryState>
  );
}
