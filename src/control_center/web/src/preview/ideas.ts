/**
 * @file The preview's idea chats and requests: one to answer, one to approve and one being built,
 * following the rules of the server's mock backends. Kept in memory until the page reloads.
 */
import type { components } from "../api/schema";
import { conflict, notFound } from "./errors";

type S = components["schemas"];
type Idea = S["IdeaView"];
type Request = S["RequestView"];

const QUESTIONS = "1. Who is it for?\n2. What does done look like?\n3. What must it never do?";
const FRAMED =
  "## Problem\n\nSix house plants need water on different days, and the fern gets missed.\n\n" +
  "## Assumptions and tests\n\n1. A fixed number of days per plant is good enough.\n" +
  "   Test: follow it for two weeks and note any dry plant.\n\n" +
  "## Recommendation\n\nBuild it small: a list of plants and one line in the morning brief.\n";
const CHECK: NonNullable<Idea["check"]> = {
  verdict: "change",
  why:
    "Fernly already sends a reminder for each plant, for $3 a month [1]. It can't put a line in your " +
    "morning brief, and people dislike that it needs an account [2]. Six plants don't need more than " +
    "that line, so leave out the page.",
  answer: "Several apps remind people to water plants.",
  points: [
    { text: "Fernly costs $3 a month and reminds you plant by plant.", source: 1 },
    { text: "Reviewers complain that it asks for an account before the first plant.", source: 2 },
    { text: "Dewdrop is free for up to 10 plants, but only on Android.", source: 3 },
  ],
  sources: [
    { number: 1, site: "fernly.example", url: "https://fernly.example/pricing" },
    { number: 2, site: "reviews.example", url: "https://reviews.example/fernly" },
    { number: 3, site: "dewdrop.example", url: "https://dewdrop.example/" },
  ],
  searched: ["house plant watering reminder app price complaints"],
  ignored: 0,
  earlier_plan: false,
};
const REQUIREMENTS =
  "# Reading list\n\n## Problem\n- Books to read are scattered over several notes.\n\n" +
  "## Done when\n1. Given a new title, when it is saved, then it shows at the top of the list\n" +
  "2. Given a finished book, when it is ticked, then it leaves the list\n";

const idea = (id: string, text: string, state: Idea["state"]): Idea => ({
  id,
  idea: text,
  state,
  turns: [{ role: "planner", text: QUESTIONS }],
  rounds_left: 2,
  framed: state === "asking" ? "" : FRAMED,
  note_rel: "",
  request_rel: state === "confirmed" ? `requests/${id}.md` : "",
  check: null,
});

const IDEAS: Idea[] = [
  idea(
    "idea-mock-1",
    "Remind me when the house plants need water. I keep forgetting the fern.",
    "asking",
  ),
  idea("idea-mock-a", "A page with the books I want to read", "confirmed"),
  idea("idea-mock-b", "Sort the garden beds by name", "confirmed"),
];

const request = (id: string, state: Request["state"], note: string): Request => ({
  id,
  title: "Reading list",
  state,
  note,
  updated: "2026-01-02T12:00:00Z",
  requirements: REQUIREMENTS,
  digest: "a".repeat(64),
});

const REQUESTS: Request[] = [
  request("idea-mock-a", "wait_owner", "read the requirements"),
  request("idea-mock-b", "building", "2 of 3 tasks done"),
];

function find(id: string): Idea {
  const found = IDEAS.find((one) => one.id === id);
  if (!found) throw notFound("No such idea.");
  return found;
}

function need(one: Idea, state: Idea["state"]): Idea {
  if (one.state !== state) throw conflict("This idea isn't at that step.");
  return one;
}

const frame = (one: Idea) => Object.assign(one, { state: "framed", framed: FRAMED });

/** Every idea chat, newest first. */
export const ideaList = (): S["IdeaList"] => ({
  ideas: IDEAS.map((one) => ({ id: one.id, title: one.idea.slice(0, 80), state: one.state })),
});

/** One idea chat. */
export const ideaView = (id: string): Idea => ({ ...find(id) });

/** Opens an idea chat with the made-up questions. */
export function startIdea(text: string): Idea {
  const made = idea(`idea-mock-${IDEAS.length}`, text, "asking");
  IDEAS.unshift(made);
  return { ...made };
}

/** Adds an answer; the made-up planner asks one more round, then frames. */
export function answerIdea(id: string, text: string): Idea {
  const one = need(find(id), "asking");
  one.turns = [...one.turns, { role: "owner", text }];
  if (one.rounds_left === 0) return { ...frame(one) };
  one.turns = [...one.turns, { role: "planner", text: QUESTIONS }];
  one.rounds_left -= 1;
  return { ...one };
}

/** Frames an idea now. */
export const frameIdea = (id: string): Idea => ({ ...frame(need(find(id), "asking")) });

/** Frames a framed idea again after a change. */
export function reviseIdea(id: string, text: string): Idea {
  const one = need(find(id), "framed");
  one.turns = [...one.turns, { role: "planner", text: one.framed ?? "" }, { role: "owner", text }];
  if (one.check) one.check = { ...one.check, earlier_plan: true };
  return { ...one };
}

/** Looks a framed idea up on the made-up web. */
export const checkIdea = (id: string): Idea => ({
  ...Object.assign(need(find(id), "framed"), { check: CHECK }),
});

/** Sends a framed idea on; the preview has no planner, so it stays "Sent". */
export const confirmIdea = (id: string): Idea => ({
  ...Object.assign(need(find(id), "framed"), { state: "confirmed" }),
});

/** The requests as the queue would report them. */
export const requestList = (): S["RequestList"] => ({
  available: true,
  problem: "",
  requests: REQUESTS.map(({ id, title, state, note, updated }) => ({
    id,
    title,
    state,
    note,
    updated,
  })),
});

/** One request with its requirements. */
export function requestView(id: string): Request {
  const found = REQUESTS.find((one) => one.id === id);
  if (!found) throw notFound("No such request.");
  return found;
}

/** Approves the requirements with this digest. */
export function approveRequest(id: string, digest: string): void {
  const one = requestView(id);
  if (one.state !== "wait_owner") throw conflict("This request isn't waiting for your approval.");
  if (one.digest !== digest) throw conflict("The requirements changed. Read them again.");
  Object.assign(one, { state: "planning", note: "splitting the work" });
}

/** Cancels a request. */
export function cancelRequest(id: string): void {
  Object.assign(requestView(id), { state: "cancelled", note: "" });
}
