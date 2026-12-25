/**
 * @file The words of a monthly recap: months, money, titles and sentences (spec 20.9).
 *
 * The figures come from the server. The sentences are fixed and state what happened; they never
 * judge how the money was spent.
 */
import type { FinanceRecap, RecapTitle } from "../../../api/types";

const MONTHS =
  "January February March April May June July August September October November December".split(
    " ",
  );
const WEEKDAYS = "Mondays Tuesdays Wednesdays Thursdays Fridays Saturdays Sundays".split(" ");
const NUMBERS = "zero one two three four five six seven eight nine ten".split(" ");

/** What each title is called on screen. */
export const TITLES: Record<RecapTitle, string> = {
  big: "The big one",
  regular: "The regular",
  quiet: "The quiet one",
  steady: "The steady one",
  full: "The full one",
};

/** The month's place in the year, 0 to 11, from "2026-11". */
export const monthIndex = (month: string) => Number(month.slice(5)) - 1;

/** "November" from "2026-11". */
export const monthName = (month: string) => MONTHS[monthIndex(month)] ?? month;

/** "November 2026" from "2026-11". */
export const monthAndYear = (month: string) => `${monthName(month)} ${month.slice(0, 4)}`;

/** The month before, as "October". */
export const monthBefore = (month: string) => MONTHS[(monthIndex(month) + 11) % 12] ?? "";

/** Whole dollars from cents, "$1,240", with a minus sign for a debt. */
export const usd = (cents: number) =>
  `${cents < 0 ? "−" : ""}$${Math.round(Math.abs(cents) / 100).toLocaleString("en-US")}`;

/** Dollars and cents, "$12.50". */
export const exact = (cents: number) =>
  `${cents < 0 ? "−" : ""}$${(Math.abs(cents) / 100).toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;

/** Small numbers as words, the rest as digits. */
export const inWords = (count: number) => NUMBERS[count] ?? String(count);

/** "1 payment", "3 payments". */
export const counted = (count: number, thing: string) =>
  `${count} ${thing}${count === 1 ? "" : "s"}`;

/** A category as shown: "uncategorized" is the one name the server writes in lower case. */
export const named = (category: string) => category.charAt(0).toUpperCase() + category.slice(1);

/** The payments that aren't housing, which leads every month. */
export function besidesHousing(recap: FinanceRecap) {
  const housing = new Set(recap.categories.filter((c) => c.housing).map((c) => c.category));
  return recap.payments.filter((payment) => !housing.has(payment.category));
}

const reasons: Record<RecapTitle, (recap: FinanceRecap) => string> = {
  big: (recap) => {
    const biggest = recap.payments.find((payment) => payment.id === recap.biggest);
    if (!biggest || !recap.money_out_cents) return "";
    const share = Math.round((biggest.cents / recap.money_out_cents) * 100);
    return `One payment, ${usd(biggest.cents)} at ${biggest.place}, was ${share}% of what went out.`;
  },
  regular: ({ place }) =>
    `${counted(place?.visits ?? 0, "visit")} to ${place?.name ?? ""}, more than anywhere else.`,
  quiet: ({ quiet }) => `${counted(quiet?.days.length ?? 0, "day")} without a single payment.`,
  steady: ({ month }) => `What went out was within 5% of ${monthBefore(month)}.`,
  full: ({ payments }) => {
    const places = new Set(payments.map((payment) => payment.place.toLowerCase())).size;
    return `${counted(payments.length, "payment")} at ${counted(places, "place")}.`;
  },
};

/** The one line under the month's title that says why it got it. */
export const titleReason = (recap: FinanceRecap): string =>
  recap.title ? reasons[recap.title](recap) : "";

/** How a category's place in the list moved, or null when the months can't be compared. */
export function moved(
  { month }: FinanceRecap,
  rank: number,
  { previous_cents, previous_rank }: FinanceRecap["categories"][number],
): string | null {
  if (previous_cents === null) return null;
  const before = monthBefore(month);
  if (previous_rank === null) return `New since ${before}`;
  if (previous_rank === rank) return `Same spot as ${before}`;
  const steps = Math.abs(previous_rank - rank);
  return `${previous_rank > rank ? "Up" : "Down"} ${steps} from ${before}`;
}

/** What the cover says: how to play it, or which accounts leave cards out. */
export const coverNote = ({ month, waiting }: FinanceRecap) =>
  waiting.length === 0
    ? "About a minute. Tap or swipe."
    : `Some cards wait for statements that cover all of ${monthName(month)}: ${waiting.join(", ")}.`;

/** "Saturdays were the favorite.", or nothing without one. */
export const favoriteDay = (weekday: number | null) =>
  weekday === null ? "" : ` ${WEEKDAYS[weekday] ?? ""} were the favorite.`;

/** What the longest stretch of days without a payment was. */
export function quietRun(recap: FinanceRecap): string {
  const { longest = 0, longest_ends: ends = null } = recap.quiet ?? {};
  if (longest < 2 || ends === null) return "No two of them were in a row.";
  return `The longest run was ${inWords(longest)} days, ending on ${monthName(recap.month)} ${ends}.`;
}

/** The heading of the budget card. */
export function budgetsHeld(recap: FinanceRecap): string {
  const all = recap.budgets.length;
  const held = recap.budgets.filter((line) => line.cents <= line.budget_cents).length;
  if (all === 1) return held === 1 ? "Your budget held" : "Your budget went over";
  if (held === all) return `All ${inWords(all)} budgets held`;
  if (held === 0) return `None of the ${inWords(all)} budgets held`;
  return `${named(inWords(held))} of ${inWords(all)} budgets held`;
}
