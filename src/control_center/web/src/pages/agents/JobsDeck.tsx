/**
 * @file The Live deck (spec 7.13, decision 125) on real jobs, shared by Jobs and Today's Live
 * widget: the total speed, its waveform and every job's agent in orbit. Working agents sit close
 * and write; the next few in line sleep further out; a failed job's agent wears a clay ring.
 * Pressing a face opens its job.
 */
import { useLocalQueueRuns } from "../../api/queries";
import type { QueueRun, QueueTask } from "../../api/types";
import { LiveDeck, type DeckFace } from "../../components/LiveDeck";
import { agentOf, jobLink, SHOWN, titleOf, upNext } from "./words";

const NEXT_SHOWN = 4;
const FAILED_SHOWN = 3;

/** A job as the deck draws it. */
function face(task: QueueTask, state: DeckFace["session_state"], run?: QueueRun): DeckFace {
  const agent = agentOf(task);
  return {
    id: task.id,
    employee_name: agent.name,
    department: agent.department,
    item: titleOf(task),
    state: state === "running" ? "generating" : state === "blocked" ? "blocked" : "idle",
    session_state: state,
    tokens_per_second: run?.tokens_per_second ?? null,
  };
}

/** The deck for the queue's jobs. */
export function JobsDeck({ tasks }: { tasks: QueueTask[] }) {
  const running = tasks.filter((task) => task.state === "running");
  // A private job's steps are never asked for, so it glows without a speed.
  const runs = useLocalQueueRuns(
    running.map((task) => ({
      id: SHOWN.has(task.data_class) ? task.id : null,
      attempt: task.attempts,
    })),
  );
  const failed = tasks.filter((task) => task.state === "blocked").slice(0, FAILED_SHOWN);
  const next = upNext(tasks).slice(0, NEXT_SHOWN);
  const faces = [
    ...running.map((task, index) => face(task, "running", runs[index]?.data)),
    ...failed.map((task) => face(task, "blocked")),
    ...next.map((task) => face(task, "queued")),
  ];
  return <LiveDeck tasks={faces} to={jobLink} />;
}
