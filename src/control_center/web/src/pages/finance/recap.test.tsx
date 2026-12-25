/**
 * @file The monthly recaps on Finance: which cards a month gets, what they say, and playing one
 * from its cover to its report, against the preview's mock world.
 */
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import type { FinanceRecap, RecapTitle } from "../../api/types";
import { Bus } from "../../preview/bus";
import { handle } from "../../preview/server";
import { buildWorld } from "../../preview/world";
import { renderPage } from "../../test/render";
import { cardsOf, type CardActions } from "./recap/cards";
import { guessScale } from "./recap/GuessCard";
import { budgetsHeld, coverNote, moved, quietRun, titleReason, usd } from "./recap/words";
import { Recaps } from "./Recaps";

const world = buildWorld(new Bus(), () => new Date("2026-10-28T12:00:00Z"));
const september = world.fixtures.recaps[0] as FinanceRecap;

/** What a month with a missing statement looks like. */
const partial: FinanceRecap = {
  ...september,
  waiting: ["Example Card ••0002"],
  compared: false,
  money_in_cents: null,
  money_out_cents: null,
  categories: september.categories.map((line) => ({
    ...line,
    previous_cents: null,
    previous_rank: null,
  })),
  place: null,
  quiet: null,
  budgets: [],
  title: null,
  biggest: null,
};

const act: CardActions = {
  onRows: vi.fn(),
  onReport: vi.fn(),
  onNext: vi.fn(),
  onAgain: vi.fn(),
  onGuessed: vi.fn(),
};

const ids = (recap: FinanceRecap) => cardsOf(recap).map((card) => card.id);

/** Renders one card and returns its text. */
function textOf(recap: FinanceRecap, id: string): string {
  const card = cardsOf(recap).find((each) => each.id === id);
  const { container, unmount } = render(<div>{card?.render(act)}</div>);
  const text = container.textContent;
  unmount();
  return text;
}

beforeEach(() => {
  vi.stubGlobal("fetch", (url: string, init: RequestInit = {}) => {
    const path = url.replace(/^\/api\/v1/, "");
    const { status, body } = handle(world, {
      method: init.method ?? "GET",
      path,
      body: undefined,
      stepUp: null,
    });
    return Promise.resolve(new Response(JSON.stringify(body), { status }));
  });
  // jsdom has no layout: a card is 100 wide, and a scroll arrives at once.
  Object.defineProperty(HTMLElement.prototype, "clientWidth", { configurable: true, value: 100 });
  HTMLElement.prototype.scrollTo = function scrollTo(this: HTMLElement, options?: unknown) {
    this.scrollLeft = (options as ScrollToOptions).left ?? 0;
    fireEvent.scroll(this);
  } as typeof HTMLElement.prototype.scrollTo;
});

test("a full month has every card, and a missing statement leaves out what it can't back", () => {
  expect(ids(september)).toEqual(
    "cover guess flow five grew place days budgets worth title poster".split(" "),
  );
  expect(ids(partial)).toEqual(["cover", "five", "worth", "poster"]);
  expect(textOf(partial, "cover")).toContain("cover all of September: Example Card ••0002.");
  expect(textOf(partial, "five")).toContain("so far, after housing");
  expect(textOf(partial, "poster")).toContain("At a glance");
  expect(textOf(partial, "poster")).not.toMatch(/Went out|Stayed|Most visited|No-spend/);
});

test("a month without anything still opens and closes", () => {
  const empty = { ...september, payments: [], categories: [], budgets: [], net_worth: [] };
  const recap = { ...empty, money_in_cents: 0, money_out_cents: 0, place: null, quiet: null };
  expect(ids({ ...recap, title: null })).toEqual(["cover", "poster"]);
});

test("the money card is honest about a month without income or with more out than in", () => {
  const flow = (came: number, went: number) =>
    textOf({ ...september, money_in_cents: came, money_out_cents: went }, "flow");
  expect(flow(500_000, 200_000)).toContain("$5,000 came in. $2,000 went out.");
  expect(flow(500_000, 200_000)).toMatch(/\$3,000.*stayed with you/);
  expect(flow(200_000, 500_000)).toMatch(/\$3,000.*more went out than came in/);
  expect(flow(0, 500_000)).toMatch(/^\$5,000.*went out/);
});

test("net worth going down says down, and a debt has a minus sign", () => {
  const worth = { ...september, net_worth: [{ month: "2026-09", cents: -120_000 }] };
  expect(textOf({ ...worth, net_worth_change_cents: -5000 }, "worth")).toContain("Down $50 since");
  expect(textOf({ ...worth, net_worth_change_cents: null }, "worth")).toMatch(/−\$1,200$/);
});

test.each<[RecapTitle, string]>([
  ["regular", "11 visits to Blue Door Coffee, more than anywhere else."],
  ["quiet", "13 days without a single payment."],
  ["steady", "What went out was within 5% of August."],
  ["full", "24 payments at 8 places."],
])("the title %s says why", (title, reason) => {
  const quiet = {
    days: Array.from({ length: 13 }, (_, n) => n + 1),
    longest: 13,
    longest_ends: 13,
  };
  const payments = september.payments.slice(0, 24);
  const places = new Set(payments.map((payment) => payment.place)).size;
  expect(titleReason({ ...september, quiet, payments, title })).toBe(
    title === "full" ? reason.replace("8", String(places)) : reason,
  );
});

test("the big one names the payment that the server chose", () => {
  const august = world.fixtures.recaps[1] as FinanceRecap;
  expect(titleReason(august)).toBe("One payment, $612 at Harbor Cycles, was 23% of what went out.");
});

test("the words around a number fit it", () => {
  const line = september.categories[0] as FinanceRecap["categories"][number];
  const move = (rank: number, before: number | null, cents: number | null = 1) =>
    moved(september, rank, { ...line, previous_cents: cents, previous_rank: before });
  expect(move(1, 3)).toBe("Up 2 from August");
  expect(move(3, 1)).toBe("Down 2 from August");
  expect(move(2, 2)).toBe("Same spot as August");
  expect(move(2, null)).toBe("New since August");
  expect(move(2, null, null)).toBeNull();

  const budget = (...spent: number[]) =>
    budgetsHeld({
      ...september,
      budgets: spent.map((cents, n) => ({ category: String(n), budget_cents: 10, cents })),
    });
  expect(budget(10)).toBe("Your budget held");
  expect(budget(11)).toBe("Your budget went over");
  expect(budget(1, 2)).toBe("All two budgets held");
  expect(budget(1, 11, 11)).toBe("One of three budgets held");
  expect(budget(11, 11)).toBe("None of the two budgets held");

  const run = (longest: number, ends: number | null) =>
    quietRun({ ...september, quiet: { days: [], longest, longest_ends: ends } });
  expect(run(1, 4)).toBe("No two of them were in a row.");
  expect(run(3, 9)).toBe("The longest run was three days, ending on September 9.");
  expect(coverNote(september)).toBe("About a minute. Tap or swipe.");
  expect(usd(-150_049)).toBe("−$1,500");
  expect([guessScale(100), guessScale(240_735), guessScale(200_000_000)]).toEqual([
    500, 5000, 3_000_000,
  ]);
});

/** Opens September from its cover. */
async function play() {
  renderPage(<Recaps principal="owner" />);
  await userEvent.click(
    await screen.findByRole("button", { name: "Play the September 2026 recap" }),
  );
  const story = await screen.findByRole("dialog", { name: "September 2026 recap" });
  await within(story).findByRole("region", { name: "September, your month in money" });
  return story;
}

test("the arrow keys and the buttons turn cards, but the slider keeps its keys", async () => {
  const story = await play();
  await userEvent.keyboard("{ArrowRight}");
  const slider = within(story).getByRole("slider", { name: "Your guess" });
  slider.focus();
  await userEvent.keyboard("{ArrowLeft}");
  expect(
    within(story).getByRole("region", { name: "Guess how much went out" }),
  ).not.toHaveAttribute("inert");

  await userEvent.click(within(story).getByRole("button", { name: "Lock it in" }));
  expect(within(story).getByText(/^You said \$2,000\. \$407 away\.$/)).toBeInTheDocument();
  await userEvent.click(within(story).getByRole("button", { name: "Next" }));
  expect(within(story).getByRole("region", { name: "Money in and out" })).not.toHaveAttribute(
    "inert",
  );
  await userEvent.click(within(story).getByRole("button", { name: "Previous card" }));
  expect(
    within(story).getByRole("region", { name: "Guess how much went out" }),
  ).not.toHaveAttribute("inert");
});

test("a card's payments open in a sheet, and Escape closes one thing at a time", async () => {
  const story = await play();
  await userEvent.keyboard("{ArrowRight}{ArrowRight}");
  const count = september.payments.length;
  await userEvent.click(within(story).getByRole("button", { name: `See the ${count} payments` }));
  const sheet = await screen.findByRole("dialog", { name: "Went out" });
  expect(within(sheet).getByText("$2,407.35")).toBeInTheDocument();
  expect(within(sheet).getAllByRole("listitem")).toHaveLength(count);

  await userEvent.keyboard("{Escape}");
  await waitFor(() => expect(screen.queryByRole("dialog", { name: "Went out" })).toBeNull());
  expect(story).toBeInTheDocument();
  await userEvent.keyboard("{Escape}");
  await waitFor(() => expect(story).not.toBeInTheDocument());
  expect(screen.getByRole("button", { name: "Play the September 2026 recap" })).toHaveFocus();
});

test("the last card has the report, which never says close, and plays again", async () => {
  const story = await play();
  for (let card = 0; card < 10; card += 1) await userEvent.keyboard("{ArrowRight}");
  await userEvent.click(within(story).getByRole("button", { name: "Full report" }));
  const report = await screen.findByRole("heading", { name: "Statements" });
  const sheet = report.closest('[role="dialog"]') as HTMLElement;
  expect(sheet).toHaveAccessibleName("September 2026 recap");
  expect(sheet).not.toHaveTextContent(/monthly close/i);
  await userEvent.keyboard("{Escape}");
  await userEvent.click(within(story).getByRole("button", { name: "Play again" }));
  expect(
    within(story).getByRole("region", { name: "September, your month in money" }),
  ).not.toHaveAttribute("inert");
});

test("moves between own accounts are listed as not counted", () => {
  const moves = [{ ...(september.payments[0] as FinanceRecap["payments"][number]), id: "m" }];
  const card = cardsOf({ ...september, moves }).find((each) => each.id === "flow");
  render(<div>{card?.render(act)}</div>);
  fireEvent.click(screen.getByRole("button", { name: /^See the/ }));
  expect(act.onRows).toHaveBeenCalledWith({
    title: "Went out",
    payments: september.payments,
    moves,
  });
});

test("a principal without months sees when the first comes", async () => {
  renderPage(<Recaps principal="mom" />);
  expect(await screen.findByText(/^No recaps yet\./)).toBeInTheDocument();
});
