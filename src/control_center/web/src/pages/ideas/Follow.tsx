/**
 * @file A confirmed idea as a request: approve exactly what it must do, then follow it until it
 * can be installed. Every state comes from the queue's last report.
 */
import { Check, ChevronRight } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { useAction } from "../../api/actions";
import { send } from "../../api/client";
import type { RequestView } from "../../api/types";
import { HoldButton } from "../../components/HoldButton";
import { Markdown } from "../../components/Markdown";
import { SparkSays } from "./Talk";
import { isOver } from "./words";

interface Step {
  title: string;
  next: string;
  to?: { path: string; label: string };
}

const STEPS: Step[] = [
  { title: "You asked for it", next: "" },
  { title: "Write what it must do", next: "The planner does this" },
  { title: "You approve it", next: "No code before that" },
  { title: "Build it", next: "Tests first, then code", to: { path: "/agents", label: "Jobs" } },
  { title: "Review and merge", next: "Every check has to pass" },
  { title: "You install it", next: "One passkey tap", to: { path: "/updates", label: "Updates" } },
];

const STEP_AT: Record<RequestView["state"], number | null> = {
  planning: 1,
  wait_owner: 2,
  building: 3,
  review: 4,
  merged: 5,
  parked: null,
  cancelled: null,
};

/** The step a request is on. Planning comes twice: before the approval and after it. */
function stepOf(request: RequestView): number | null {
  return request.state === "planning" && request.digest ? 3 : STEP_AT[request.state];
}

/** One step; only the present one carries the queue's note and its way out. */
function PathStep({
  step,
  when,
  note,
}: {
  step: Step;
  when: "done" | "now" | "next";
  note: string;
}) {
  const now = when === "now";
  return (
    <li data-s={when} aria-current={now ? "step" : undefined}>
      <span className="idea-dot" aria-hidden="true">
        {when === "done" && <Check size={14} />}
      </span>
      <span className="stack" style={{ ["--gap" as string]: "2px" }}>
        <span className={when === "next" ? undefined : "row-title"}>
          {step.title}
          {when === "done" && <span className="visually-hidden">, done</span>}
        </span>
        {when !== "done" && <span className="muted small">{note || step.next}</span>}
      </span>
      {now && step.to && (
        <Link to={step.to.path} className="btn">
          {step.to.label}
          <ChevronRight size={14} aria-hidden="true" />
        </Link>
      )}
    </li>
  );
}

/** The way from the idea to the installed feature, with the present step marked. */
function Path({ at, note }: { at: number; note: string }) {
  return (
    <ol className="idea-path" aria-label="Where this request is">
      {STEPS.map((step, i) => (
        <PathStep
          key={step.title}
          step={step}
          when={i < at ? "done" : i === at ? "now" : "next"}
          note={i === at ? note : ""}
        />
      ))}
    </ol>
  );
}

/** Ends the work on a request. */
function Cancel({ id }: { id: string }) {
  const [sent, setSent] = useState(false);
  const action = useAction<true>({ refresh: ["local-queue"] });
  const cancel = async () => {
    const path = `/requests/${encodeURIComponent(id)}/cancel`;
    if (await action.run(() => send("POST", path).then(() => true as const))) setSent(true);
  };
  if (sent) return <p className="muted small">Cancelled. The queue stops at its next check.</p>;
  return (
    <HoldButton
      label="Cancel this request"
      disabled={action.busy}
      onConfirm={() => void cancel()}
    />
  );
}

/** The text the Owner approves, and the button that sends back its digest. */
function Approve({ request, onSent }: { request: RequestView; onSent: () => void }) {
  const action = useAction<true>({ refresh: ["local-queue"] });
  const approve = async () => {
    const path = `/requests/${encodeURIComponent(request.id)}/approve`;
    const body = { digest: request.digest };
    if (await action.run(() => send("POST", path, body).then(() => true as const))) onSent();
  };
  return (
    <section className="card idea-form" aria-label="What it must do">
      <SparkSays title="Check what it must do" line="Building starts when you approve" />
      <Markdown text={request.requirements} />
      {request.digest ? (
        <>
          <button
            type="button"
            className="btn primary"
            disabled={action.busy}
            onClick={() => void approve()}
          >
            Approve
          </button>
          <p className="muted small">
            This text becomes public with the code. If it's wrong, cancel and start again.
          </p>
        </>
      ) : (
        <p className="status-attention" role="status">
          ▲ This text can't be approved, because parts of it can't be shown here. Cancel it and
          start again.
        </p>
      )}
    </section>
  );
}

/** Where an approved, building or ended request stands. */
function Progress({ request, sent }: { request: RequestView; sent: boolean }) {
  const at = sent ? 3 : stepOf(request);
  const note = sent ? "Approved. The queue picks it up at its next check." : request.note;
  return (
    <>
      <section className="card">
        {at === null ? (
          <p role="status">
            {request.state === "cancelled" ? "Cancelled." : "▲ Stopped."} {note}
          </p>
        ) : (
          <Path at={at} note={note} />
        )}
      </section>
      {request.requirements && (
        <details className="card">
          <summary>What it must do</summary>
          <Markdown text={request.requirements} />
        </details>
      )}
    </>
  );
}

/** A confirmed idea the queue hasn't reported yet. */
export function Sent() {
  return (
    <section className="card">
      <Path at={1} note="Sent. The queue picks it up at its next check." />
    </section>
  );
}

/** One request: approve it, then follow it. */
export function Follow({ request }: { request: RequestView }) {
  // The queue's report still says "waiting for you" until it picks the approval up.
  const [approved, setApproved] = useState("");
  const waiting = request.state === "wait_owner";
  const sent = waiting && approved !== "" && approved === request.digest;
  return (
    <>
      {waiting && !sent ? (
        <Approve request={request} onSent={() => setApproved(request.digest)} />
      ) : (
        <Progress request={request} sent={sent} />
      )}
      {!isOver(request.state) && <Cancel id={request.id} />}
    </>
  );
}
