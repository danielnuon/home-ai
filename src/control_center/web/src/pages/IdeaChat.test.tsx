/**
 * @file The idea chat: each question has its own box and the answers go out as one message; typed
 * answers survive "Skip the rest"; an approval sends back exactly the digest that was shown; and
 * ideas join the requests they became.
 */
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { expect, test } from "vitest";
import type { IdeaView, RequestView } from "../api/types";
import { fakeServer, renderPage, type SentRequest } from "../test/render";
import IdeaChat from "./IdeaChat";
import {
  answerRoom,
  joinAnswers,
  MESSAGE_MAX,
  questionsOf,
  shortTitle,
  workRows,
} from "./ideas/words";

const ID = "idea-20260102-030405-abcdef";
const DIGEST = "b".repeat(64);
const idea = (over: Partial<IdeaView> = {}): IdeaView => ({
  id: ID,
  idea: "Water the plants\nThe fern most of all",
  state: "asking",
  turns: [{ role: "planner", text: "1. Which plants?\n2. How should it tell you?" }],
  rounds_left: 2,
  framed: "",
  note_rel: "",
  request_rel: "",
  check: null,
  ...over,
});
const framed = idea({
  state: "framed",
  framed: "## Problem\n\nPlants dry out.\n",
  note_rel: "drafts/x.md",
});
const request = (over: Partial<RequestView> = {}): RequestView => ({
  id: ID,
  title: "Plant list",
  state: "wait_owner",
  note: "read the requirements",
  updated: null,
  requirements:
    "# Plant list\n\n## Done when\n1. Given a dry plant, when it is morning, then it shows\n",
  digest: DIGEST,
  ...over,
});

type Handlers = Record<string, (sent: SentRequest) => unknown>;

function open(path: string, now: IdeaView | null, asked: RequestView[] = [], more: Handlers = {}) {
  const sent = fakeServer({
    "GET /api/v1/idea-chats": () => ({
      ideas: now ? [{ id: now.id, title: "Water the plants", state: now.state }] : [],
    }),
    "GET /api/v1/requests": () => ({ available: true, problem: "", requests: asked }),
    ...(now && { [`GET /api/v1/idea-chats/${ID}`]: () => now }),
    ...Object.fromEntries(asked.map((r) => [`GET /api/v1/requests/${r.id}`, () => r])),
    ...more,
  });
  renderPage(
    <Routes>
      <Route path="/idea-chats" element={<IdeaChat />} />
      <Route path="/idea-chats/:id" element={<IdeaChat />} />
    </Routes>,
    path,
  );
  return () => sent.filter((one) => one.method === "POST").map((one) => [one.path, one.body]);
}

test("a new idea is sent as typed and opens its questions", async () => {
  const posts = open("/idea-chats", idea(), [], { "POST /api/v1/idea-chats": () => idea() });
  expect(screen.getByRole("button", { name: "Start" })).toBeDisabled();
  await userEvent.type(screen.getByLabelText("What do you want?"), " Water the plants ");
  await userEvent.click(screen.getByRole("button", { name: "Start" }));
  expect(await screen.findByLabelText("Which plants?")).toBeInTheDocument();
  expect(posts()).toEqual([["/api/v1/idea-chats", { text: "Water the plants" }]]);
});

test("each question has a box and a blank one goes out as skipped", async () => {
  const posts = open(`/idea-chats/${ID}`, idea(), [], {
    [`POST /api/v1/idea-chats/${ID}/answer`]: () => idea(),
  });
  expect(await screen.findByText(/Round 1 of 3/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Send answers" })).toBeDisabled();
  await userEvent.type(screen.getByLabelText("Which plants?"), "The fern");
  await userEvent.click(screen.getByRole("button", { name: "Send answers" }));
  const text = "1. Which plants?\nThe fern\n\n2. How should it tell you?\n(skipped)";
  await waitFor(() => expect(posts()).toEqual([[`/api/v1/idea-chats/${ID}/answer`, { text }]]));
});

test("a refused answer keeps what was typed", async () => {
  open(`/idea-chats/${ID}`, idea(), [], {
    [`POST /api/v1/idea-chats/${ID}/answer`]: () => ({
      status: 409,
      body: { error: "conflict", reason: "The local model didn't finish. Try again." },
    }),
  });
  await userEvent.type(await screen.findByLabelText("Which plants?"), "The fern");
  await userEvent.click(screen.getByRole("button", { name: "Send answers" }));
  expect(await screen.findByText("The local model didn't finish. Try again.")).toBeInTheDocument();
  expect(screen.getByLabelText("Which plants?")).toHaveValue("The fern");
});

test("Skip the rest frames at once, after sending anything typed", async () => {
  const answers = {
    [`POST /api/v1/idea-chats/${ID}/answer`]: () => idea({ rounds_left: 1 }),
    [`POST /api/v1/idea-chats/${ID}/frame`]: () => framed,
  };
  const posts = open(`/idea-chats/${ID}`, idea(), [], answers);
  const skip = await screen.findByRole("button", { name: "Skip the rest" });
  await userEvent.click(skip);
  await waitFor(() =>
    expect(posts().map(([path]) => path)).toEqual([`/api/v1/idea-chats/${ID}/frame`]),
  );
  await userEvent.type(screen.getByLabelText("Which plants?"), "The fern");
  await userEvent.click(skip);
  await waitFor(() =>
    expect(posts().map(([path]) => path)).toEqual(
      ["frame", "answer", "frame"].map((step) => `/api/v1/idea-chats/${ID}/${step}`),
    ),
  );
});

test("when framing fails after the answers were saved, the page says so and reads them", async () => {
  let saved = false;
  const sent = fakeServer({
    [`GET /api/v1/idea-chats/${ID}`]: () =>
      saved
        ? idea({
            turns: [
              ...idea().turns,
              { role: "owner", text: "The fern" },
              { role: "planner", text: "1. How often?" },
            ],
            rounds_left: 1,
          })
        : idea(),
    "GET /api/v1/requests": () => ({ available: true, problem: "", requests: [] }),
    [`POST /api/v1/idea-chats/${ID}/answer`]: () => {
      saved = true;
      return idea({ rounds_left: 1 });
    },
    [`POST /api/v1/idea-chats/${ID}/frame`]: () => ({
      status: 409,
      body: { error: "conflict", reason: "No" },
    }),
  });
  renderPage(
    <Routes>
      <Route path="/idea-chats/:id" element={<IdeaChat />} />
    </Routes>,
    `/idea-chats/${ID}`,
  );
  await userEvent.type(await screen.findByLabelText("Which plants?"), "The fern");
  await userEvent.click(screen.getByRole("button", { name: "Skip the rest" }));
  expect(await screen.findByText(/Your answers are saved/)).toBeInTheDocument();
  expect(await screen.findByLabelText("How often?")).toHaveValue("");
  expect(sent.filter((one) => one.path.endsWith("/answer"))).toHaveLength(1);
});

test("a framed idea can be changed or confirmed, not both at once", async () => {
  const posts = open(`/idea-chats/${ID}`, framed, [], {
    [`POST /api/v1/idea-chats/${ID}/revise`]: () => framed,
  });
  expect(await screen.findByText("Plants dry out.")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Open the saved note" })).toHaveAttribute(
    "href",
    "/notes/internal/drafts/x.md",
  );
  expect(screen.getByRole("button", { name: "Looks right" })).toBeEnabled();
  await userEvent.type(screen.getByLabelText("Something off?"), "Only the fern");
  expect(screen.getByRole("button", { name: "Looks right" })).toBeDisabled();
  await userEvent.click(screen.getByRole("button", { name: "Send the change" }));
  await waitFor(() =>
    expect(posts()).toEqual([[`/api/v1/idea-chats/${ID}/revise`, { text: "Only the fern" }]]),
  );
});

test("Looks right confirms the idea", async () => {
  const posts = open(`/idea-chats/${ID}`, framed, [], {
    [`POST /api/v1/idea-chats/${ID}/confirm`]: () => idea({ state: "confirmed" }),
  });
  await userEvent.click(await screen.findByRole("button", { name: "Looks right" }));
  await waitFor(() => expect(posts()).toEqual([[`/api/v1/idea-chats/${ID}/confirm`, undefined]]));
});

test("a confirmed idea the queue hasn't reported says it was sent", async () => {
  open(`/idea-chats/${ID}`, idea({ state: "confirmed" }));
  expect(await screen.findByText(/Sent. The queue picks it up/)).toBeInTheDocument();
});

test("approving sends the digest that was shown and then waits for the queue", async () => {
  const posts = open(`/idea-chats/${ID}`, idea({ state: "confirmed" }), [request()], {
    [`POST /api/v1/requests/${ID}/approve`]: () => null,
  });
  expect(await screen.findByText(/Given a dry plant/)).toBeInTheDocument();
  expect(screen.getByText(/This text becomes public/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Approve" }));
  expect(await screen.findByText(/Approved. The queue picks it up/)).toBeInTheDocument();
  expect(posts()).toEqual([[`/api/v1/requests/${ID}/approve`, { digest: DIGEST }]]);
  expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
});

test("a refused approval keeps the button", async () => {
  open(`/idea-chats/${ID}`, idea({ state: "confirmed" }), [request()], {
    [`POST /api/v1/requests/${ID}/approve`]: () => ({
      status: 409,
      body: { error: "conflict", reason: "The requirements changed. Read them again." },
    }),
  });
  await userEvent.click(await screen.findByRole("button", { name: "Approve" }));
  expect(await screen.findByText("The requirements changed. Read them again.")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Approve" })).toBeEnabled();
});

test("requirements without a digest can't be approved", async () => {
  open(`/idea-chats/${ID}`, idea({ state: "confirmed" }), [request({ digest: "" })]);
  expect(await screen.findByText(/can't be approved/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
});

test.each([
  ["planning", "", "Write what it must do"],
  ["planning", DIGEST, "Build it"],
  ["building", DIGEST, "Build it"],
  ["review", DIGEST, "Review and merge"],
  ["merged", DIGEST, "You install it"],
] as const)("a request in %s is on the right step", async (state, digest, step) => {
  open(`/idea-chats/${ID}`, idea({ state: "confirmed" }), [request({ state, digest })]);
  const path = await screen.findByRole("list", { name: "Where this request is" });
  const now = within(path)
    .getAllByRole("listitem")
    .find((item) => item.getAttribute("aria-current") === "step");
  expect(now).toHaveTextContent(step);
  expect(now).toHaveTextContent("read the requirements");
});

test("a finding's request has no idea to read, and an ended one can't be cancelled", async () => {
  const done = request({ id: "finding-1", state: "cancelled", note: "" });
  open("/idea-chats/finding-1", null, [done]);
  expect(await screen.findByText(/^Cancelled\./)).toBeInTheDocument();
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Plant list");
  expect(screen.queryByRole("button", { name: /Hold to cancel/ })).not.toBeInTheDocument();
});

test("cancelling takes a hold and tells the queue once", async () => {
  const posts = open(`/idea-chats/${ID}`, idea({ state: "confirmed" }), [request()], {
    [`POST /api/v1/requests/${ID}/cancel`]: () => null,
  });
  const button = await screen.findByRole("button", { name: /Hold to cancel this request/ });
  fireEvent.click(button);
  expect(posts()).toEqual([]);
  fireEvent.pointerDown(button);
  expect(
    await screen.findByText("Cancelled. The queue stops at its next check.", undefined, {
      timeout: 3000,
    }),
  ).toBeInTheDocument();
  expect(posts()).toEqual([[`/api/v1/requests/${ID}/cancel`, undefined]]);
});

test("the joined answers always fit in one message", () => {
  const questions = ["a".repeat(300), "b", "c"];
  const longest = "x".repeat(answerRoom(questions));
  expect(joinAnswers(questions, [longest, longest, longest]).length).toBeLessThanOrEqual(
    MESSAGE_MAX,
  );
});

test("questions lose their numbers; a turn without any shows whole; the Owner's turn asks none", () => {
  expect(questionsOf(idea())).toEqual(["Which plants?", "How should it tell you?"]);
  expect(questionsOf(idea({ turns: [{ role: "planner", text: "Which?" }] }))).toEqual(["Which?"]);
  expect(questionsOf(idea({ turns: [{ role: "owner", text: "1. Me" }] }))).toEqual([]);
});

test("a request replaces its idea, keeps its title, and what needs the Owner comes first", () => {
  const rows = workRows(
    {
      ideas: [
        { id: "idea-1", title: "Mine", state: "confirmed" },
        { id: "idea-2", title: "Second", state: "asking" },
      ],
    },
    {
      available: true,
      problem: "",
      requests: [
        request({ id: "finding-9", state: "merged", title: "" }),
        request({ id: "idea-1", state: "building", note: "2 of 3 tasks done" }),
      ],
    },
  );
  expect(rows.map((row) => [row.id, row.title, row.now, row.needs])).toEqual([
    ["idea-2", "Second", "Spark has questions", "Answer"],
    ["idea-1", "Mine", "Building: 2 of 3 tasks done", ""],
    ["finding-9", "Untitled request", "Merged. Install it from Updates", ""],
  ]);
});

test("a page title is the first sentence, cut at a word", () => {
  expect(shortTitle("\n Water the plants. The fern too.")).toBe("Water the plants");
  const cut = shortTitle(
    "A list of every single book that anybody in this house wants to read soon",
  );
  expect(cut).toBe("A list of every single book that anybody in…");
  expect(shortTitle("x".repeat(60))).toHaveLength(49);
});

test("a web check shows what was found, the sources and what was searched, and says it stays out", async () => {
  let now = framed;
  const checked = {
    answer: "One app does it.",
    points: [{ text: "Fernly costs 3 dollars. **https://bad.example**", source: 1 }],
    sources: [{ number: 1, site: "fernly.example", url: "https://fernly.example/" }],
    searched: ["plant watering app price"],
    ignored: 1,
    unread: false,
    earlier_plan: false,
  };
  const posts = open(`/idea-chats/${ID}`, framed, [], {
    [`GET /api/v1/idea-chats/${ID}`]: () => now,
    [`POST /api/v1/idea-chats/${ID}/check`]: () => (now = { ...framed, check: checked }),
  });
  expect(await screen.findByText(/leave this Mac/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Check it on the web" }));
  expect(await screen.findByText("What exists already")).toBeInTheDocument();
  const card = within(screen.getByRole("region", { name: "Web check" }));
  // A stranger's markup stays text: the only link is the source.
  expect(card.getAllByRole("link").map((a) => a.getAttribute("href"))).toEqual([
    "https://fernly.example/",
  ]);
  expect(card.getByText(/“plant watering app price”/)).toHaveTextContent("Left out 1 page");
  expect(card.getByText(/None of this joins the plan/)).toBeInTheDocument();
  expect(posts()).toEqual([[`/api/v1/idea-chats/${ID}/check`, undefined]]);
});

test("a check from before the last change says so", async () => {
  const check = {
    answer: "",
    points: [],
    sources: [],
    searched: ["x"],
    ignored: 0,
    unread: false,
    earlier_plan: true,
  };
  open(`/idea-chats/${ID}`, { ...framed, check });
  expect(await screen.findByText("From before your last change")).toBeInTheDocument();
  expect(screen.getByText("The search found nothing useful.")).toBeInTheDocument();
});

test("pages nobody could read never look like an empty search", async () => {
  const check = {
    answer: "",
    points: [],
    sources: [{ number: 1, site: "fernly.example", url: "https://fernly.example/" }],
    searched: ["x"],
    ignored: 0,
    unread: true,
    earlier_plan: false,
  };
  open(`/idea-chats/${ID}`, { ...framed, check });
  expect(await screen.findByText(/couldn't read the pages/)).toBeInTheDocument();
  expect(screen.queryByText("The search found nothing useful.")).not.toBeInTheDocument();
  expect(screen.getByRole("link", { name: "1 fernly.example" })).toBeInTheDocument();
});
