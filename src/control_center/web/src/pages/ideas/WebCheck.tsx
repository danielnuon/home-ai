/**
 * @file "Check it on the web": what exists already, set beside what the plan needs. Strangers wrote
 * the pages, so their words show as plain text and never join the plan; to use something, the
 * Owner says so in their own words.
 */
import { Globe } from "lucide-react";
import { useAction } from "../../api/actions";
import { send } from "../../api/client";
import type { IdeaCheckView, IdeaView } from "../../api/types";
import { SparkSays } from "./Talk";
import { ideaLink } from "./words";

const VERDICT: Record<IdeaCheckView["verdict"], string> = {
  exists: "Something already does this",
  partly: "Something does part of this",
  none: "Nothing found does this",
  unsure: "The web doesn't settle it",
};

/** What the plan needs, and which page says that something does it. */
function Needs({ check }: { check: IdeaCheckView }) {
  const said = { yes: "Found", no: "Missing", silent: "Not mentioned" };
  return (
    <ul className="idea-needs" aria-label="What your plan needs">
      {check.needs.map((need, i) => (
        <li key={i}>
          <span>{need.text}</span>
          <span className={need.covered === "yes" ? undefined : "muted"}>
            {said[need.covered]}
            {need.source > 0 && ` [${need.source}]`}
          </span>
        </li>
      ))}
    </ul>
  );
}

/** What was found, each point with the number of its source. */
function Found({ check }: { check: IdeaCheckView }) {
  return (
    <>
      {check.points.length > 0 ? (
        <ul className="idea-found">
          {check.points.map((point, i) => (
            <li key={i}>
              {point.text} <span className="muted">[{point.source}]</span>
            </li>
          ))}
        </ul>
      ) : (
        <p>{check.answer || "The search found nothing useful."}</p>
      )}
      {check.sources.length > 0 && (
        <p className="idea-sources" aria-label="Sources">
          {check.sources.map((source) => (
            <a key={source.number} href={source.url} target="_blank" rel="noreferrer">
              {source.number} {source.site}
            </a>
          ))}
        </p>
      )}
      <p className="muted small">
        Searched for {check.searched.map((words) => `“${words}”`).join(", then ")}.
        {check.ignored > 0 &&
          ` Left out ${check.ignored} ${check.ignored === 1 ? "page" : "pages"} that tried to give orders.`}
      </p>
    </>
  );
}

/** The button before the first check, then the result. */
export function WebCheck({ idea }: { idea: IdeaView }) {
  const action = useAction<IdeaView>({ refresh: ["ideas"] });
  const { check } = idea;
  const run = () => void action.run(() => send("POST", `${ideaLink(idea.id)}/check`));
  return (
    <section className="card idea-form" aria-label="Web check">
      <SparkSays
        title={check ? VERDICT[check.verdict] : "Does this exist already?"}
        line={
          check
            ? check.earlier_plan
              ? "From before your last change"
              : "What the web says about it"
            : "Spark looks for tools, prices and complaints"
        }
        busy={action.busy}
      />
      {check && check.needs.length > 0 && <Needs check={check} />}
      {check && <Found check={check} />}
      <button type="button" className="btn" disabled={action.busy} onClick={run}>
        <Globe size={16} aria-hidden="true" />
        {check ? "Check again" : "Check it on the web"}
      </button>
      <p className="muted small">
        {check
          ? "None of this joins the plan. To use something from it, say so below."
          : "A few search words from your idea leave this Mac."}
      </p>
    </section>
  );
}
