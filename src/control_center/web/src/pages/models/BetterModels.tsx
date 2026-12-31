/**
 * @file Better models: for each kind of work, the model in use beside the best one the last test
 * run found. Reading only: a run is started, and a model switched, elsewhere.
 */
import { ChevronRight } from "lucide-react";
import { useState } from "react";
import { useModelFinder } from "../../api/queries";
import type { FinderRow, ModelFinder } from "../../api/types";
import { useOpen } from "../../components/BuildGate";
import { Section } from "../../components/Page";
import { QueryState } from "../../components/QueryState";
import { Sheet } from "../../components/Sheet";
import { StatusText } from "../../design/status";
import { writtenWords } from "../capture/words";

const WORK: Record<string, string> = {
  CONVERSE: "Chat",
  REASON: "Planning",
  EXTRACT: "Reading facts from text",
  CODE: "Coding",
  REVIEW: "Reviewing",
  WRITE: "Writing",
  EMBED: "Search",
  VISION: "Reading pictures",
};
const REFUSED = "refused";

const workName = (family: string) => WORK[family] ?? family;
const percent = (score: number | null) => (score === null ? "–" : `${Math.round(score * 100)}%`);
const speed = (tps: number | null) => (tps === null ? "–" : `${Math.round(tps)} tok/s`);
/** Whether both sides were tested, so that a difference means something. */
const compared = ({ found, current, found_score: b, current_score: a }: FinderRow) =>
  found !== "" && found !== current && a !== null && b !== null;

/** "+6 points", in whole points of the scores as shown. */
function gain({ found_score, current_score }: FinderRow): string {
  const points = Math.round((found_score ?? 0) * 100) - Math.round((current_score ?? 0) * 100);
  return points > 0 ? `+${points} ${points === 1 ? "point" : "points"}` : "Slightly better";
}

/** How one kind of work came out: better, keep, or nothing to say. */
function Outcome({ row }: { row: FinderRow }) {
  if (row.better)
    return <StatusText value={{ status: "healthy", label: gain(row) }} className="small" />;
  return <span className="muted small">{row.found ? "Keep current" : "Not compared"}</span>;
}

/** The two scores as bars, the one in use on top. */
function Bars({ row }: { row: FinderRow }) {
  const width = (score: number | null) => ({ width: `${(score ?? 0) * 100}%` });
  return (
    <span className="duel" aria-hidden="true">
      <i style={width(row.current_score)} />
      {compared(row) && (
        <i className={row.better ? "win" : "lose"} style={width(row.found_score)} />
      )}
    </span>
  );
}

/** One kind of work; opens the comparison. */
function WorkRow({ row, onOpen }: { row: FinderRow; onOpen: () => void }) {
  const sides = [`${row.current} ${percent(row.current_score)}`];
  if (compared(row)) sides.push(`${row.found} ${percent(row.found_score)}`);
  return (
    <button type="button" className="list-row" onClick={onOpen}>
      <span className="grow stack" style={{ ["--gap" as string]: "4px" }}>
        <span className="row">
          <span className="grow row-title">{workName(row.family)}</span>
          <Outcome row={row} />
        </span>
        <Bars row={row} />
        <span className="muted small">{sides.join(" · ")}</span>
      </span>
      <ChevronRight size={16} className="muted" aria-hidden="true" />
    </button>
  );
}

/** Both models, line by line; the better figure is green. */
function Versus({ row }: { row: FinderRow }) {
  const wins = (a: number | null, b: number | null) =>
    a !== null && b !== null && b > a ? "status-healthy" : "";
  return (
    <div className="stack">
      <table className="versus">
        <thead>
          <tr>
            <td />
            <th scope="col">
              Now
              <b>{row.current}</b>
            </th>
            <th scope="col">
              Found
              <b>{row.found || "None"}</b>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <th scope="row">Test score</th>
            <td>{percent(row.current_score)}</td>
            <td className={wins(row.current_score, row.found_score)}>{percent(row.found_score)}</td>
          </tr>
          <tr>
            <th scope="row">Speed</th>
            <td>{speed(row.current_tps)}</td>
            <td className={wins(row.current_tps, row.found_tps)}>{speed(row.found_tps)}</td>
          </tr>
        </tbody>
      </table>
      <p className="muted small">Nothing has changed. This only shows what the tests found.</p>
    </div>
  );
}

/** Models the run wouldn't test, each with why. */
function Refused({ refused }: { refused: ModelFinder["refused"] }) {
  return (
    <ul className="list">
      {refused.map((model) => (
        <li key={model.name} className="list-row">
          <span className="grow stack" style={{ ["--gap" as string]: "2px" }}>
            <span className="row-title">{model.name}</span>
            <span className="muted small">{model.reasons.join(", ")}</span>
          </span>
        </li>
      ))}
    </ul>
  );
}

/** The run in one line. */
const summary = (run: ModelFinder) =>
  `${run.tested} tested, ${run.refused.length} refused. ` +
  (run.complete ? "Nothing changes by itself." : "The run stopped early, so it picks nothing.");

/** The run's result: a row for each kind of work, and the refused models. */
function Result({ run }: { run: ModelFinder }) {
  const [open, setOpen] = useState("");
  const row = run.rows.find(({ family }) => family === open);
  const refused = open === REFUSED;
  return (
    <>
      <p className="muted small">{summary(run)}</p>
      <div className="list">
        {run.rows.map((item) => (
          <WorkRow key={item.family} row={item} onOpen={() => setOpen(item.family)} />
        ))}
        {run.refused.length > 0 && (
          <button type="button" className="list-row" onClick={() => setOpen(REFUSED)}>
            <span className="grow row-title">{run.refused.length} refused</span>
            <ChevronRight size={16} className="muted" aria-hidden="true" />
          </button>
        )}
      </div>
      <Sheet
        open={row !== undefined || refused}
        title={refused ? "Refused models" : workName(open)}
        onClose={() => setOpen("")}
      >
        {refused && <Refused refused={run.refused} />}
        {row && <Versus row={row} />}
      </Sheet>
    </>
  );
}

/** The section, once its server half works on this Brain. */
export function BetterModels() {
  return useOpen("/model-finder") ? <Loaded /> : null;
}

/** The section with the last run in it. */
function Loaded() {
  const query = useModelFinder();
  const finished = query.data?.finished;
  return (
    <Section
      title="Better models"
      aside={finished ? `Last run ${writtenWords(finished)}` : undefined}
    >
      <QueryState query={query}>
        {(run) =>
          run.available ? <Result run={run} /> : <p className="list empty">{run.problem}</p>
        }
      </QueryState>
    </Section>
  );
}
