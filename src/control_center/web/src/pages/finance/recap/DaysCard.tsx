/** @file The recap card with the month as a calendar: days without spending stand out. */
import type { FinanceRecap } from "../../../api/types";
import { after } from "./art";
import type { Rows } from "./cards";
import { Figure } from "./Figure";
import { besidesHousing, exact, monthName, quietRun } from "./words";

const LETTERS = ["S", "M", "T", "W", "T", "F", "S"];

interface DaysProps {
  recap: FinanceRecap;
  onRows: (rows: Rows) => void;
}

/** How large each day's dot is, from 0 to 1, by what was spent that day besides housing. */
function sizes(recap: FinanceRecap): Map<number, number> {
  const spent = new Map<number, number>();
  for (const { day, cents } of besidesHousing(recap)) spent.set(day, (spent.get(day) ?? 0) + cents);
  const most = Math.max(...spent.values(), 1);
  return new Map([...spent].map(([day, cents]) => [day, Math.sqrt(cents / most)]));
}

/** The calendar. A day with payments opens them. */
export function DaysCard({ recap, onRows }: DaysProps) {
  const quiet = new Set(recap.quiet?.days);
  const size = sizes(recap);
  const [year = 0, month = 1] = recap.month.split("-").map(Number);
  const blank = new Date(year, month - 1, 1).getDay();
  const days = Array.from({ length: recap.days_in_month }, (_, n) => n + 1);
  const open = (day: number) =>
    onRows({
      title: `${monthName(recap.month)} ${day}`,
      payments: recap.payments.filter((payment) => payment.day === day),
    });
  const spent = (day: number) =>
    recap.payments.filter((p) => p.day === day).reduce((sum, p) => sum + p.cents, 0);
  return (
    <>
      <Figure value={quiet.size} show={String} className="recap-count" />
      <h2 className="recap-in" style={after(0.15)}>
        {quiet.size === 1 ? "day" : "days"} with no spending
      </h2>
      <div className="recap-days">
        {LETTERS.map((letter, n) => (
          <small key={n} aria-hidden="true">
            {letter}
          </small>
        ))}
        {days.map((day) => {
          const style = {
            ...after(0.3 + day * 0.025),
            gridColumnStart: ((blank + day - 1) % 7) + 1,
          };
          return quiet.has(day) ? (
            <span key={day} className="recap-day none recap-in" style={style}>
              <i>{day}</i>
            </span>
          ) : (
            <button
              key={day}
              type="button"
              className="recap-day recap-in"
              style={{ ...style, ["--size" as string]: size.get(day) ?? 0 }}
              aria-label={`${monthName(recap.month)} ${day}, ${exact(spent(day))}`}
              onClick={() => open(day)}
            >
              <i>{day}</i>
            </button>
          );
        })}
      </div>
      <p className="recap-end recap-in" style={after(1.2)}>
        {quietRun(recap)} Tap an orange day to see it.
      </p>
    </>
  );
}
