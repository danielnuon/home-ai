/**
 * @file The cards of a monthly recap, and which of them a month has (spec 20.9).
 *
 * A card appears only when the server sent what it shows, so a missing statement or a first month
 * makes the story shorter, never wrong. A card's own controls open the payments behind it.
 */
import { Check } from "lucide-react";
import type { ReactNode } from "react";
import type { FinanceRecap, RecapPayment } from "../../../api/types";
import {
  after,
  BudgetArt,
  budgetColor,
  CompareArt,
  HillsArt,
  lookOf,
  RingsArt,
  TankArt,
} from "./art";
import { GuessCard } from "./GuessCard";
import { DaysCard } from "./DaysCard";
import { Figure } from "./Figure";
import * as words from "./words";

/** What the payments sheet shows. */
export interface Rows {
  title: string;
  payments: RecapPayment[];
  /** Payments between own accounts, which are listed but not counted. */
  moves?: RecapPayment[];
}

/** What a card can ask the story to do. */
export interface CardActions {
  onRows: (rows: Rows) => void;
  onReport: () => void;
  onNext: () => void;
  onAgain: () => void;
  /** The guess was locked in, so the story may move on. */
  onGuessed: () => void;
}

/** One card of the story. */
export interface Card {
  id: string;
  /** What a screen reader calls the card. */
  label: string;
  ground: string;
  ink: string;
  /** Whether the bar and buttons above the card are dark. */
  light: boolean;
  render: (act: CardActions) => ReactNode;
}

type Make = (recap: FinanceRecap) => Card | null;

const { usd, monthName, monthBefore, named, counted } = words;

/** The quiet button that opens the payments behind a card. */
function SeeRows({ rows, act, at = 1.1 }: { rows: Rows; act: CardActions; at?: number }) {
  const count = rows.payments.length;
  return (
    <button
      type="button"
      className="recap-btn quiet recap-in"
      style={after(at)}
      onClick={() => act.onRows(rows)}
    >
      {count === 1 ? "See the payment" : `See the ${count} payments`}
    </button>
  );
}

const cover: Make = (recap) => {
  const look = lookOf(recap.month);
  const name = monthName(recap.month);
  return {
    id: "cover",
    label: `${name}, your month in money`,
    ground: look.ground,
    ink: look.ink,
    light: false,
    render: () => (
      <>
        <RingsArt look={look} />
        <div className="recap-end">
          <p className="recap-in" style={after(0.4)}>
            Your month in money
          </p>
          <h2 className="recap-month recap-in" style={after(0.5)}>
            {name}
          </h2>
          <p className="recap-in" style={after(0.7)}>
            {words.coverNote(recap)}
          </p>
        </div>
      </>
    ),
  };
};

const guess: Make = ({ money_out_cents: cents }) =>
  cents === null || cents <= 0
    ? null
    : {
        id: "guess",
        label: "Guess how much went out",
        ground: "#ffc145",
        ink: "#23201a",
        light: true,
        render: (act) => <GuessCard cents={cents} onGuessed={act.onGuessed} onNext={act.onNext} />,
      };

/** The big number of the money card and the words that go with it. */
function kept(came: number, went: number): { cents: number; says: string } {
  const left = came - went;
  if (came <= 0) return { cents: went, says: "went out" };
  if (left < 0) return { cents: -left, says: "more went out than came in" };
  return { cents: left, says: "stayed with you" };
}

const flow: Make = (recap) => {
  const { money_in_cents: came, money_out_cents: went, payments, moves } = recap;
  if (came === null || went === null || (came <= 0 && went <= 0)) return null;
  const { cents, says } = kept(came, went);
  return {
    id: "flow",
    label: "Money in and out",
    ground: "#ff7a59",
    ink: "#23130e",
    light: true,
    render: (act) => (
      <>
        <TankArt share={came > 0 ? (came - went) / came : 0} />
        {came > 0 && (
          <p className="recap-in">
            {usd(came)} came in. {usd(went)} went out.
          </p>
        )}
        <div className="recap-end">
          <Figure value={cents} show={usd} at={0.6} />
          <h2 className="recap-in" style={after(0.8)}>
            {says}
          </h2>
          {payments.length > 0 && (
            <SeeRows rows={{ title: "Went out", payments, moves }} act={act} />
          )}
        </div>
      </>
    ),
  };
};

const BARS = ["#c8452a", "#2f63c4", "#14796a", "#8f3fb0", "#8f6210"];

const five: Make = (recap) => {
  const listed = recap.categories.filter((line) => !line.housing && line.cents > 0).slice(0, 5);
  const most = listed[0]?.cents ?? 0;
  if (listed.length < 2) return null;
  const housing = recap.categories.some((line) => line.housing && line.cents > 0);
  const soFar = recap.waiting.length > 0 ? " so far" : "";
  const heading = `Your top ${words.inWords(listed.length)}${soFar}${housing ? ", after housing" : ""}`;
  return {
    id: "five",
    label: heading,
    ground: "#16264a",
    ink: "#f3efe2",
    light: false,
    render: (act) => (
      <>
        <h2 className="recap-in">{heading}</h2>
        <ol className="recap-top">
          {listed.map((line, n) => (
            <li key={line.category} className="recap-in" style={after((listed.length - n) * 0.3)}>
              <button
                type="button"
                className="recap-bar"
                style={{
                  ["--share" as string]: line.cents / most,
                  ["--fill" as string]: BARS[n],
                }}
                onClick={() =>
                  act.onRows({
                    title: named(line.category),
                    payments: recap.payments.filter((p) => p.category === line.category),
                  })
                }
              >
                <b aria-hidden="true">{n + 1}</b>
                <span>
                  <strong>{named(line.category)}</strong>
                  <small>{words.moved(recap, n + 1, line)}</small>
                </span>
                <strong>{usd(line.cents)}</strong>
              </button>
            </li>
          ))}
        </ol>
        <p className="recap-end recap-in" style={after(1.8)}>
          Tap one to see its payments.
        </p>
      </>
    ),
  };
};

/** Each category's change since the month before, the biggest rise first. */
function changes(recap: FinanceRecap) {
  return recap.categories
    .filter((line) => line.category !== "uncategorized" && line.previous_cents !== null)
    .map((line) => ({ ...line, was: line.previous_cents ?? 0 }))
    .map((line) => ({ ...line, change: line.cents - line.was }))
    .sort((a, b) => b.change - a.change);
}

const grew: Make = (recap) => {
  const all = changes(recap);
  const up = all[0];
  const down = all.at(-1);
  // Under half a dollar the card would say that nothing became nothing.
  if (!up || up.change < 50) return null;
  const heading = `${named(up.category)} grew the most`;
  return {
    id: "grew",
    label: heading,
    ground: "#a5dcc0",
    ink: "#0e2f22",
    light: true,
    render: (act) => (
      <>
        <CompareArt before={up.was} now={up.cents} />
        <h2 className="recap-in">{heading}</h2>
        <p className="recap-in" style={after(0.3)}>
          {usd(up.was)} in {monthBefore(recap.month)}, {usd(up.cents)} in {monthName(recap.month)}.
        </p>
        <div className="recap-end">
          {down && down.change <= -50 && (
            <p className="recap-in" style={after(0.9)}>
              {named(down.category)} went the other way, down {usd(-down.change)}.
            </p>
          )}
          <SeeRows
            rows={{
              title: named(up.category),
              payments: recap.payments.filter((p) => p.category === up.category),
            }}
            act={act}
          />
        </div>
      </>
    ),
  };
};

/** Stamps for each visit; a busy month shows a full card. */
const STAMPS = 12;

const place: Make = (recap) => {
  const found = recap.place;
  if (!found) return null;
  const same = (p: RecapPayment) => p.place.toLowerCase() === found.name.toLowerCase();
  return {
    id: "place",
    label: `Your most visited place, ${found.name}`,
    ground: "#4a1f4a",
    ink: "#ffe3ee",
    light: false,
    render: (act) => (
      <>
        <p className="recap-in">Your most visited place</p>
        <h2 className="recap-in recap-name" style={after(0.15)}>
          {found.name}
        </h2>
        <div className="recap-stamps" aria-hidden="true">
          {Array.from({ length: STAMPS }, (_, n) => (
            <i key={n} className={n < found.visits ? "stamped" : ""} style={after(0.5 + n * 0.12)}>
              {n < found.visits && <Check strokeWidth={3} />}
            </i>
          ))}
        </div>
        <p className="recap-in" style={after(0.5)}>
          {counted(found.visits, "visit")}, {usd(found.cents)} in all.
          {words.favoriteDay(found.weekday)}
        </p>
        <div className="recap-end">
          <SeeRows rows={{ title: found.name, payments: recap.payments.filter(same) }} act={act} />
        </div>
      </>
    ),
  };
};

const quiet: Make = (recap) =>
  !recap.quiet || recap.quiet.days.length === 0 || recap.payments.length === 0
    ? null
    : {
        id: "days",
        label: `${counted(recap.quiet.days.length, "day")} with no spending`,
        ground: "#f4efe2",
        ink: "#1f2328",
        light: true,
        render: (act) => <DaysCard recap={recap} onRows={act.onRows} />,
      };

const budgets: Make = (recap) =>
  recap.budgets.length === 0
    ? null
    : {
        id: "budgets",
        label: words.budgetsHeld(recap),
        ground: "#0f5a48",
        ink: "#eefbe9",
        light: false,
        render: () => (
          <>
            <h2 className="recap-in">{words.budgetsHeld(recap)}</h2>
            <BudgetArt budgets={recap.budgets} />
            <ul className="recap-budgets">
              {recap.budgets.map((line, n) => (
                <li key={line.category} className="recap-in" style={after(0.4 + n * 0.08)}>
                  <i style={{ background: budgetColor(line, n) }} aria-hidden="true" />
                  <span>
                    {named(line.category)}
                    <small>
                      {usd(line.cents)} of {usd(line.budget_cents)}
                      {line.cents > line.budget_cents && ", over"}
                    </small>
                  </span>
                </li>
              ))}
            </ul>
          </>
        ),
      };

const worth: Make = (recap) => {
  const now = recap.net_worth.at(-1);
  if (!now) return null;
  const change = recap.net_worth_change_cents;
  const name = monthName(recap.month);
  return {
    id: "worth",
    label: `Net worth, from the last balances in ${name}`,
    ground: "#a9d3f5",
    ink: "#10233b",
    light: true,
    render: () => (
      <>
        <HillsArt ends={recap.net_worth} />
        <p className="recap-in">Net worth, from the last balances in {name}</p>
        <Figure value={now.cents} show={usd} at={0.2} />
        {change !== null && (
          <p className="recap-in" style={after(0.5)}>
            {change < 0 ? "Down" : "Up"} {usd(Math.abs(change))} since {monthBefore(recap.month)}.
          </p>
        )}
      </>
    ),
  };
};

const title: Make = (recap) => {
  const look = lookOf(recap.month);
  if (!recap.title) return null;
  const said = words.TITLES[recap.title];
  return {
    id: "title",
    label: `If ${monthName(recap.month)} had a title: ${said}`,
    ground: look.ground,
    ink: look.ink,
    light: false,
    render: () => (
      <>
        <RingsArt look={look} small />
        <div className="recap-end">
          <p className="recap-in" style={after(0.6)}>
            If {monthName(recap.month)} had a title
          </p>
          <h2 className="recap-title recap-in" style={after(0.8)}>
            {said}
          </h2>
          <p className="recap-in" style={after(1)}>
            {words.titleReason(recap)}
          </p>
        </div>
      </>
    ),
  };
};

/** A poster tile: what it is, the value, and the tile's two colors. */
type Tile = [name: string, value: string, ground: string, ink: string];

/** The poster's tiles about the totals, which a month with a missing statement doesn't have. */
function totals({ money_in_cents: came, money_out_cents: went }: FinanceRecap): Tile[] {
  if (came === null || went === null) return [];
  const out: Tile = ["Went out", usd(went), "#16264a", "#f3efe2"];
  if (came <= 0) return [out];
  const name = came < went ? "Over what came in" : "Stayed with you";
  return [[name, usd(Math.abs(came - went)), "#ff7a59", "#23130e"], out];
}

/** The poster's tiles about where the money went and what is there. */
function highlights(recap: FinanceRecap): Tile[] {
  const { categories, place, quiet: still, net_worth: ends } = recap;
  const top = categories.find((line) => !line.housing && line.cents > 0);
  const last = ends.at(-1);
  const all: (Tile | false | undefined)[] = [
    top && [
      recap.waiting.length > 0 ? "Top category so far" : "Top category",
      named(top.category),
      "#ffc145",
      "#23201a",
    ],
    place !== null && ["Most visited", place.name, "#4a1f4a", "#ffe3ee"],
    still !== null && ["No-spend days", String(still.days.length), "#0c6b60", "#ffffff"],
    last && ["Net worth", usd(last.cents), "#a9d3f5", "#10233b"],
  ];
  return all.filter((tile) => tile !== undefined && tile !== false);
}

const poster: Make = (recap) => ({
  id: "poster",
  label: `${words.monthAndYear(recap.month)} at a glance`,
  ground: "#fbf3df",
  ink: "#1c2b2a",
  light: true,
  render: (act) => (
    <>
      <p className="recap-in">{words.monthAndYear(recap.month)}</p>
      <h2 className="recap-in" style={after(0.1)}>
        {recap.title ? words.TITLES[recap.title] : "At a glance"}
      </h2>
      <dl className="recap-poster">
        {[...totals(recap), ...highlights(recap)].map(([name, value, ground, ink], n) => (
          <div
            key={name}
            className="recap-in"
            style={{ ...after(0.2 + n * 0.08), background: ground, color: ink }}
          >
            <dt>{name}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      <div className="recap-end recap-actions recap-in" style={after(0.8)}>
        <button type="button" className="recap-btn" onClick={act.onReport}>
          Full report
        </button>
        <button type="button" className="recap-btn quiet" onClick={act.onAgain}>
          Play again
        </button>
      </div>
    </>
  ),
});

const ORDER: Make[] = [cover, guess, flow, five, grew, place, quiet, budgets, worth, title, poster];

/**
 * The cards a month has, in order.
 *
 * @param recap - The month's figures.
 * @returns The cards; the cover and the poster are always there.
 */
export function cardsOf(recap: FinanceRecap): Card[] {
  return ORDER.map((make) => make(recap)).filter((card) => card !== null);
}
