/**
 * @file The idea chat's plain rules: reading Spark's numbered questions, putting the answers into
 * one message, and joining ideas with the requests they became. Pure functions.
 */
import type { IdeaList, IdeaView, RequestList, RequestRow } from "../../api/types";

/** The server's limit for one message (`IDEA_MAX_CHARS`). */
export const MESSAGE_MAX = 4000;
/** How many parts the small meter on a request row has. */
export const METER_PARTS = 7;

/** Spark's latest questions without their numbers; empty when the last turn isn't Spark's. */
export function questionsOf(idea: IdeaView): string[] {
  const last = idea.turns.at(-1);
  if (last?.role !== "planner") return [];
  const found = last.text.split("\n").flatMap((line) => {
    const question = /^\s*\d+[.)]\s+(.*\S)\s*$/.exec(line)?.[1];
    return question ? [question] : [];
  });
  return found.length > 0 ? found : [last.text];
}

const TITLE_MAX = 48;

/** A page title from a loose idea: its first sentence, cut at a word when it is long. */
export function shortTitle(idea: string): string {
  const line = idea.split("\n").find((one) => one.trim()) ?? "Idea";
  const sentence = (line.trim().split(/(?<=[.!?])\s/)[0] ?? "").replace(/\.$/, "");
  if (sentence.length <= TITLE_MAX) return sentence;
  return `${sentence.slice(0, TITLE_MAX).replace(/\s+\S*$/, "")}…`;
}

/** One message with every question and its answer, so the model sees which belongs to which. */
export function joinAnswers(questions: string[], answers: string[]): string {
  return questions
    .map((question, i) => `${i + 1}. ${question}\n${answers[i]?.trim() || "(skipped)"}`)
    .join("\n\n");
}

/** The longest answer each box may hold so that the joined message always fits. */
export function answerRoom(questions: string[]): number {
  const fixed = joinAnswers(questions, []).length;
  return Math.max(1, Math.floor((MESSAGE_MAX - fixed) / Math.max(1, questions.length)));
}

/** One line in "Your requests". */
export interface WorkRow {
  id: string;
  title: string;
  now: string;
  /** What the Owner has to do, or "". */
  needs: string;
  /** Parts of the meter already behind it; null when there is nothing left to follow. */
  at: number | null;
}

type Stage = Pick<WorkRow, "now" | "needs" | "at">;

const IDEA_STAGE: Record<IdeaView["state"], Stage> = {
  asking: { now: "Spark has questions", needs: "Answer", at: 1 },
  framed: { now: "Spark wrote down the idea", needs: "Check it", at: 2 },
  confirmed: { now: "Sent to the planner", needs: "", at: 3 },
};

const REQUEST_STAGE: Record<RequestRow["state"], Stage> = {
  planning: { now: "Planning", needs: "", at: 3 },
  wait_owner: { now: "What it must do is ready", needs: "Approve", at: 4 },
  building: { now: "Building", needs: "", at: 5 },
  review: { now: "In review", needs: "", at: 6 },
  merged: { now: "Merged. Install it from Updates", needs: "", at: null },
  parked: { now: "Stopped", needs: "Stuck", at: null },
  cancelled: { now: "Cancelled", needs: "", at: null },
};

/** Whether work on a request has ended for good. */
export const isOver = (state: RequestRow["state"]) => state === "merged" || state === "cancelled";

function requestRow(request: RequestRow, title: string): WorkRow {
  const stage = REQUEST_STAGE[request.state];
  const quiet = isOver(request.state) || request.state === "wait_owner" || !request.note;
  const now = quiet ? stage.now : `${stage.now}: ${request.note}`;
  return { id: request.id, title, ...stage, now };
}

/**
 * Ideas and requests as one list. A request replaces the idea it came from and keeps the idea's
 * title. What needs the Owner comes first, then what is moving, then what is over.
 */
export function workRows(ideas: IdeaList | undefined, requests: RequestList | undefined) {
  const titles = new Map(ideas?.ideas.map((idea) => [idea.id, idea.title]));
  const asked = requests?.requests ?? [];
  const taken = new Set(asked.map((request) => request.id));
  const rows: WorkRow[] = [
    ...(ideas?.ideas ?? [])
      .filter((idea) => !taken.has(idea.id))
      .map((idea) => ({ id: idea.id, title: idea.title, ...IDEA_STAGE[idea.state] })),
    ...asked.map((r) => requestRow(r, titles.get(r.id) || r.title || "Untitled request")),
  ];
  const rank = (row: WorkRow) => (row.needs ? 0 : row.at === null ? 2 : 1);
  return rows.sort((a, b) => rank(a) - rank(b));
}

/** Where the page for one idea or request is. */
export const ideaLink = (id: string) => `/idea-chats/${encodeURIComponent(id)}`;
