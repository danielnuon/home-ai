/**
 * @file The chat list (decision 272): headings, finding a chat, and what can be done with one.
 * The server's answers here follow the changes sent, so each test sees what the Owner would.
 */
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import type { ChatLead, ChatPutAway, ChatThread, Thread } from "../api/types";
import { makeThread } from "../test/factories";
import { fakeServer, renderPage } from "../test/render";
import Chat from "./Chat";
import { grouped } from "./chat/ThreadList";

const ATLAS: ChatLead = {
  id: "atlas",
  name: "Atlas",
  title: "Chief of Staff",
  department: "personal",
  state: "idle",
  now: "",
};

const chatNamed = (id: string, title: string, more: Partial<Thread> = {}) =>
  makeThread({ id, title, kind: "conversation", unit_id: null, lead_id: "atlas", ...more });

const PAINT = chatNamed("TH-1", "Compare paint colors");
const BIKE = chatNamed("TH-2", "Bike tire size");
const BASE = "/api/v1/chat/atlas";

/** A server that keeps chats; `away: null` is one that can't manage them. */
function server(threads: Thread[], away: Partial<ChatPutAway> | null = {}) {
  const list = [...threads];
  const put: ChatPutAway = { archived: [], deleted: [], keep_days: 30, ...away };
  const take = (id: string) => {
    const from = [list, put.archived].find((items) => items.some((t) => t.id === id));
    const at = from?.findIndex((t) => t.id === id) ?? -1;
    const gone = put.deleted.findIndex((d) => d.thread.id === id);
    return from ? from.splice(at, 1)[0] : put.deleted.splice(gone, 1)[0]?.thread;
  };
  const answer = (id: string | null = null): ChatThread => ({
    lead: ATLAS,
    leads: [ATLAS],
    threads: [...list],
    thread: [...list, ...put.archived].find((t) => t.id === id) ?? null,
    messages: [],
    later: null,
    put_away: away && { ...put, archived: [...put.archived], deleted: [...put.deleted] },
  });
  const move = (id: string, to: (thread: Thread) => void) => () => {
    const thread = take(id);
    if (thread) to(thread);
    return answer();
  };
  const routes = [PAINT, BIKE].flatMap(({ id }) => [
    [`POST ${BASE}/${id}/archive`, move(id, (t) => put.archived.push(t))],
    [`POST ${BASE}/${id}/put-back`, move(id, (t) => list.push(t))],
    [
      `POST ${BASE}/${id}/delete`,
      move(id, (thread) => put.deleted.push({ thread, gone_at: "2099-01-01T00:00:00Z" })),
    ],
    [`POST ${BASE}/${id}/purge`, move(id, () => undefined)],
    [`PUT ${BASE}/${id}/title`, () => answer()],
    [`PUT ${BASE}/${id}/pinned`, () => answer()],
  ]);
  return fakeServer({
    [`GET ${BASE}`]: ({ query }) => answer(query.get("thread")),
    ...Object.fromEntries(routes),
  });
}

async function choose(title: string, action: string) {
  await userEvent.click(await screen.findByRole("button", { name: `More actions for ${title}` }));
  await userEvent.click(await screen.findByRole("menuitem", { name: action }));
}

test("chats stand under Pinned, then by when something last happened, the latest first", () => {
  const now = new Date(2026, 11, 24, 15, 0);
  const at = (day: number, hour: number) => new Date(2026, 11, day, hour).toISOString();
  const threads = [
    chatNamed("early", "a", { last_activity: at(24, 1) }),
    chatNamed("late", "b", { last_activity: at(24, 9) }),
    chatNamed("pin", "c", { last_activity: at(1, 9), pinned: true }),
    chatNamed("yesterday", "d", { last_activity: at(23, 23) }),
    chatNamed("old", "e", { last_activity: at(10, 9) }),
    chatNamed("unknown", "f"),
  ];
  expect(grouped(threads, now).map(([name, found]) => [name, found.map((t) => t.id)])).toEqual([
    ["Pinned", ["pin"]],
    ["Today", ["late", "early"]],
    ["This week", ["yesterday"]],
    ["Earlier", ["old", "unknown"]],
  ]);
});

test("a chat is found by its name, and nothing found offers the full search", async () => {
  server([PAINT, BIKE]);
  renderPage(<Chat />);

  const field = await screen.findByRole("searchbox", { name: "Search chats" });
  await userEvent.type(field, "PAINT");
  await waitFor(() =>
    expect(screen.queryByRole("link", { name: /Bike tire/ })).not.toBeInTheDocument(),
  );
  expect(screen.getByRole("link", { name: /Compare paint/ })).toBeInTheDocument();

  await userEvent.clear(field);
  await userEvent.type(field, "tax & rent");
  expect(await screen.findByRole("link", { name: /Search everything/ })).toHaveAttribute(
    "href",
    "/search?q=tax%20%26%20rent",
  );
});

test("archiving hides a chat at once, and Undo brings it back", async () => {
  const sent = server([PAINT, BIKE]);
  renderPage(<Chat />);

  await choose("Compare paint colors", "Archive");
  expect(await screen.findByRole("link", { name: /Archived/ })).toHaveTextContent("1");
  await waitFor(() =>
    expect(screen.queryByRole("link", { name: /Compare paint/ })).not.toBeInTheDocument(),
  );
  await userEvent.click(screen.getByRole("button", { name: "Undo" }));
  expect(await screen.findByRole("link", { name: /Compare paint/ })).toBeInTheDocument();
  expect(sent.filter((r) => r.method === "POST").map((r) => r.path)).toEqual([
    `${BASE}/TH-1/archive`,
    `${BASE}/TH-1/put-back`,
  ]);
});

test("a chat can be pinned and renamed", async () => {
  const sent = server([PAINT]);
  renderPage(<Chat />);

  await choose("Compare paint colors", "Pin");
  await choose("Compare paint colors", "Rename");
  const name = await screen.findByRole("textbox", { name: "Name" });
  await userEvent.clear(name);
  expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
  await userEvent.type(name, "Fence paint{Enter}");
  await waitFor(() => expect(sent.filter((r) => r.method === "PUT")).toHaveLength(2));
  expect(sent.filter((r) => r.method === "PUT").map((r) => [r.path, r.body])).toEqual([
    [`${BASE}/TH-1/pinned`, { pinned: true }],
    [`${BASE}/TH-1/title`, { title: "Fence paint" }],
  ]);
});

test("deleting an open chat closes it, and deleting it for good needs a hold", async () => {
  const sent = server([PAINT]);
  renderPage(<Chat />, "/chat?lead=atlas&thread=TH-1");

  await choose("Compare paint colors", "Delete");
  await userEvent.click(await screen.findByRole("link", { name: /Deleted/ }));
  const away = await screen.findByRole("region", { name: "Deleted chats" });
  expect(away).toHaveTextContent(/Gone in \d+ days/);
  expect(within(away).getByRole("button", { name: /Put back/ })).toBeInTheDocument();

  await userEvent.click(within(away).getByRole("button", { name: /for good/ }));
  const hold = await screen.findByRole("button", { name: /Hold to delete for good/i });
  const purged = () => sent.some((r) => r.path.endsWith("/purge"));
  await userEvent.click(hold);
  expect(purged()).toBe(false);
  vi.useFakeTimers({ shouldAdvanceTime: true });
  fireEvent.pointerDown(hold);
  vi.advanceTimersByTime(1300);
  vi.useRealTimers();
  await waitFor(() => expect(purged()).toBe(true));
  expect(await screen.findByText("Nothing here.")).toBeInTheDocument();
});

test("work can only be archived, and a server that can't do this offers nothing", async () => {
  server([makeThread({ id: "TH-1", title: "Lease case", kind: "case", lead_id: "atlas" })]);
  const { unmount } = renderPage(<Chat />);
  await userEvent.click(await screen.findByRole("button", { name: /More actions for Lease/ }));
  expect(await screen.findByRole("menuitem", { name: "Archive" })).toBeInTheDocument();
  expect(screen.queryByRole("menuitem", { name: "Delete" })).not.toBeInTheDocument();
  unmount();

  server([PAINT], null);
  renderPage(<Chat />);
  expect(await screen.findByRole("link", { name: /Compare paint/ })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /More actions/ })).not.toBeInTheDocument();
});
