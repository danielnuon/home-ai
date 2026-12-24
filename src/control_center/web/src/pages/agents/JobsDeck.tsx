/**
 * @file The Live deck (spec 7.13, decision 125) on real jobs, shared by Jobs and Today's Live
 * widget: the total speed, its waveform and each agent in orbit. Working agents sit close and
 * write; pressing one opens its job. An agent with no job sleeps further out and opens its own page.
 */
import { useLocalQueueRuns } from "../../api/queries";
import type { QueueTask } from "../../api/types";
import { LiveDeck, type DeckFace } from "../../components/LiveDeck";
import { crew, jobLink, SHOWN, team, titleOf } from "./words";

/** The deck for the queue's jobs, in a queue that runs `workers` at once. */
export function JobsDeck({ tasks, workers }: { tasks: QueueTask[]; workers: number }) {
  const running = tasks.filter((task) => task.state === "running");
  // A private job's steps are never asked for, so it glows without a speed.
  const runs = useLocalQueueRuns(
    running.map((task) => ({
      id: SHOWN.has(task.data_class) ? task.id : null,
      attempt: task.attempts,
    })),
  );
  const agents = crew(tasks);
  const working = running.map((task, index): DeckFace => {
    const agent = agents.get(task.id);
    return {
      id: jobLink(task),
      employee_name: agent?.name ?? "",
      department: agent?.department ?? "foundation",
      item: titleOf(task),
      state: "generating",
      session_state: "running",
      tokens_per_second: runs[index]?.data?.tokens_per_second ?? null,
    };
  });
  const busy = new Set([...agents.values()].map((agent) => agent.id));
  const asleep = team(workers)
    .filter((agent) => !busy.has(agent.id))
    .map((agent): DeckFace => ({
      id: `/personas/${agent.id}`,
      employee_name: agent.name,
      department: agent.department,
      item: agent.name,
      state: "idle",
      session_state: "queued",
      tokens_per_second: null,
    }));
  // Each face's id is the page it opens.
  return <LiveDeck tasks={[...working, ...asleep]} to={(face) => face.id} />;
}
