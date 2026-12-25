/**
 * @file The pictures behind a recap's cards: rings, the tank that fills to what stayed, two
 * circles that compare a category's months, the budget rings and the net worth hills. Each is
 * decoration beside the same facts in words, so all are hidden from screen readers.
 */
import type { ReactNode } from "react";
import type { FinanceRecap } from "../../../api/types";
import { monthIndex } from "./words";

/** A month's own colors: ground, ink and the three of its rings. */
export interface Look {
  ground: string;
  ink: string;
  rings: readonly [string, string, string];
}

const LOOKS: readonly Look[] = [
  { ground: "#0f5a48", ink: "#eefbe9", rings: ["#ffd35c", "#8fe3c0", "#0f5a48"] },
  { ground: "#4a1f4a", ink: "#ffe3ee", rings: ["#d6336c", "#ff8fb8", "#4a1f4a"] },
  { ground: "#16264a", ink: "#f3efe2", rings: ["#4f8df0", "#8fd3ff", "#16264a"] },
  { ground: "#0b3f3c", ink: "#fbf3df", rings: ["#ffc145", "#ff7a59", "#0b3f3c"] },
];

/** The look of a month; neighbours never share one. */
export const lookOf = (month: string): Look => LOOKS[(monthIndex(month) + 1) % 4] as Look;

/** A delay for an entrance, in seconds, as the style sheet reads it. */
export const after = (seconds: number) => ({ ["--after" as string]: `${seconds}s` });

/** Where a shape grows from, in the picture's own units. */
const from = (x: number, y: number, seconds: number) => ({
  ...after(seconds),
  transformOrigin: `${x}px ${y}px`,
});

function Backdrop({ children }: { children: ReactNode }) {
  return (
    <svg
      className="recap-art"
      viewBox="0 0 390 800"
      preserveAspectRatio="xMidYMid slice"
      aria-hidden="true"
    >
      {children}
    </svg>
  );
}

interface RingsProps {
  look: Look;
  x: number;
  y: number;
  step: number;
  /** How many rings, the innermost included. */
  count: number;
}

/** Concentric rings in the month's colors, the outermost drawn first. */
function Rings({ look, x, y, step, count }: RingsProps) {
  const [core, bright, ground] = look.rings;
  const fill = (n: number) => (n % 2 === 1 ? ground : n === 0 || n % 4 === 0 ? core : bright);
  return (
    <>
      {Array.from({ length: count }, (_, i) => count - 1 - i).map((n) => (
        <circle
          key={n}
          className="recap-grow"
          style={from(x, y, n * 0.1)}
          cx={x}
          cy={y}
          r={step * 0.9 + n * step}
          fill={fill(n)}
        />
      ))}
    </>
  );
}

/** The rings that open and close a story. */
export function RingsArt({ look, small = false }: { look: Look; small?: boolean }) {
  return (
    <Backdrop>
      <Rings
        look={look}
        x={small ? 195 : 235}
        y={small ? 270 : 215}
        step={small ? 34 : 50}
        count={small ? 5 : 6}
      />
    </Backdrop>
  );
}

/** A tank filled to the share of the money that stayed. */
export function TankArt({ share }: { share: number }) {
  const level = 800 * (1 - Math.min(Math.max(share, 0.08), 0.8));
  return (
    <Backdrop>
      <path
        className="recap-grow"
        style={from(195, 800, 0.2)}
        d={`M0 ${level}C65 ${level - 34} 130 ${level - 34} 195 ${level}S325 ${level + 34} 390 ${level}V820H0Z`}
        fill="#ffd9c7"
      />
    </Backdrop>
  );
}

/** Two circles whose areas are the category's spending in the month before and this month. */
export function CompareArt({ before, now }: { before: number; now: number }) {
  const radius = (cents: number) => Math.sqrt(cents / Math.max(before, now, 1)) * 98;
  return (
    <Backdrop>
      <circle
        className="recap-grow"
        style={from(125, 420, 0.3)}
        cx={125}
        cy={420}
        r={Math.max(radius(before), 6)}
        fill="#0e2f22"
      />
      <circle
        className="recap-grow"
        style={from(258, 420, 0.7)}
        cx={258}
        cy={420}
        r={radius(now)}
        fill="#ff7a59"
      />
    </Backdrop>
  );
}

const RING_COLORS = ["#ffd35c", "#8fe3c0", "#8fd3ff", "#ffb3d1", "#d5f28a"];
const OVER = "#ff9b7d";

/** How many budgets get a ring; the list beside them has them all. */
const RINGED = 5;

/** The color of a budget line's ring and dot; without a ring, the dot is plain. */
export function budgetColor(line: FinanceRecap["budgets"][number], index: number): string {
  if (line.cents > line.budget_cents) return OVER;
  return RING_COLORS[index] ?? "currentColor";
}

/** One ring per budget, filled to the share that was spent. */
export function BudgetArt({ budgets }: { budgets: FinanceRecap["budgets"] }) {
  return (
    <svg className="recap-rings" viewBox="0 0 310 310" aria-hidden="true">
      <g transform="rotate(-90 155 155)" fill="none" strokeWidth={19} strokeLinecap="round">
        {budgets.slice(0, RINGED).map((line, n) => {
          const r = 142 - n * 25;
          const share = Math.min(line.cents / line.budget_cents, 1);
          return (
            <g key={line.category}>
              <circle cx={155} cy={155} r={r} stroke="#ffffff1c" />
              {share > 0 && (
                <circle
                  className="recap-arc"
                  style={after(0.2 + n * 0.12)}
                  cx={155}
                  cy={155}
                  r={r}
                  pathLength={100}
                  strokeDasharray={`${share * 100} 100`}
                  stroke={budgetColor(line, n)}
                />
              )}
            </g>
          );
        })}
      </g>
    </svg>
  );
}

/** Net worth at each month's end as a row of hills, with a dot on the last one. */
export function HillsArt({ ends }: { ends: FinanceRecap["net_worth"] }) {
  const cents = ends.map((end) => end.cents);
  const low = Math.min(...cents);
  const span = Math.max(...cents) - low;
  const points = cents.map((value, n) => ({
    x: (n / Math.max(cents.length - 1, 1)) * 390,
    y: 690 - (span > 0 ? (value - low) / span : 0.5) * 250,
  }));
  const line = points
    .map(({ x, y }, n) => {
      const last = points[n - 1];
      return last ? `C${last.x + 30} ${last.y},${x - 30} ${y},${x} ${y}` : `M${x} ${y}`;
    })
    .join("");
  const peak = points.at(-1) ?? { x: 390, y: 565 };
  return (
    <Backdrop>
      <path
        className="recap-grow"
        style={from(0, 800, 0.3)}
        d={`${line}H400V820H0Z`}
        fill="#4f8df0"
      />
      <g transform="translate(0 74)">
        <path
          className="recap-grow"
          style={from(0, 800, 0.5)}
          d={`${line}H400V820H0Z`}
          fill="#16264a"
        />
      </g>
      <circle
        className="recap-grow"
        style={from(372, peak.y, 1)}
        cx={372}
        cy={peak.y}
        r={13}
        fill="#ff7a59"
      />
    </Backdrop>
  );
}
