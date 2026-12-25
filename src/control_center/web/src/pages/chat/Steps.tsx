/**
 * @file What a lead did to write a reply (decision 270): one quiet line beside the lead's face.
 * While it works the line says what it is doing now; afterwards it sums up ("Looked in 3 places").
 * Pressing it lists every step with its small result.
 */
import { ChevronRight } from "lucide-react";
import { useId, useState } from "react";
import type { ChatLead, ChatMessage, ChatStep } from "../../api/types";
import { Avatar } from "../../components/Avatar";
import { Reveal } from "../../components/Reflow";

/** The line once the steps are over: the one step's own words, or how many there were. */
function stepsSummary(steps: ChatStep[]): string {
  const [first] = steps;
  if (first && steps.length === 1) return first.done;
  return steps.every((step) => step.look)
    ? `Looked in ${steps.length} places`
    : `Took ${steps.length} steps`;
}

/** What the line says, or null for a reply that has nothing to say about how it was written. */
export function stepsLine(message: ChatMessage): string | null {
  const running = message.steps.findLast((step) => step.state === "running");
  if (message.streaming && running) return running.doing;
  if (message.streaming && !message.text) return "Thinking";
  return message.steps.length > 0 ? stepsSummary(message.steps) : null;
}

/** One step in the open list. */
function StepRow({ step }: { step: ChatStep }) {
  const result = step.state === "failed" ? "Didn't work" : step.result;
  return (
    <li>
      <span>{step.state === "running" ? step.doing : step.done}</span>
      {result && <span className="muted">{result}</span>}
    </li>
  );
}

/** The step line above a reply, and the list it opens. */
export function Steps({ message, lead }: { message: ChatMessage; lead: ChatLead }) {
  const [open, setOpen] = useState(false);
  const list = useId();
  const line = stepsLine(message);
  if (line === null) return null;
  const live = message.streaming && !message.text;
  const state = live ? (line === "Thinking" ? "thinking" : "tool") : "idle";
  const pressable = message.steps.length > 0;
  return (
    <div className="chat-steps" data-live={live ? "" : undefined}>
      <div className="chat-steps-line">
        <Avatar department={lead.department} state={state} name={lead.name} size={28} />
        {pressable ? (
          <button
            type="button"
            aria-expanded={open}
            aria-controls={open ? list : undefined}
            onClick={() => setOpen(!open)}
          >
            {line}
            <ChevronRight size={16} aria-hidden="true" />
          </button>
        ) : (
          <span>{line}</span>
        )}
      </div>
      <Reveal when={open && pressable} id={list} className="chat-steps-list">
        <ol>
          {message.steps.map((step) => (
            <StepRow key={step.id} step={step} />
          ))}
        </ol>
      </Reveal>
    </div>
  );
}
