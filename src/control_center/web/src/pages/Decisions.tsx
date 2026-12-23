/**
 * @file Decisions: why the agents did what they did (decision 258). Each job step's stated reason
 * from its timeline, newest first, filterable by job, route and words. Read-only.
 *
 * Not the v1 critical-decision log, which is not restored.
 */
import { useState } from "react";
import { useQueueDecisions } from "../api/queries";
import type { QueueDecision, QueueDecisions, Row } from "../api/types";
import { FilterChips, optionsOf, useFilters } from "../components/FilterChips";
import { Page, Section } from "../components/Page";
import { QueryState } from "../components/QueryState";
import { RowList } from "../components/Rows";
import { ago } from "./agents/words";

const ROUTE_LABELS: Record<QueueDecision["route"], string> = { local: "Local", burst: "Burst" };

/** The decisions that match the chosen job, route and words (case ignored). */
export function matching(
  decisions: QueueDecision[],
  job: string | null,
  route: string | null,
  words: string,
): QueueDecision[] {
  const needle = words.trim().toLowerCase();
  return decisions.filter(
    (d) =>
      (job === null || d.id === job) &&
      (route === null || d.route === route) &&
      (needle === "" || d.reason.toLowerCase().includes(needle)),
  );
}

/** One row per decision: the reason, then job, step and when; opens the job's timeline. */
export function decisionRow(decision: QueueDecision, now = Date.now()): Row {
  const when = decision.time ? ago(decision.time, now) : "";
  const meta = [decision.id, `step ${decision.step}`, when].filter(Boolean).join(" · ");
  return {
    id: `${decision.id}/${decision.attempt}/${decision.step}`,
    title: decision.reason,
    meta,
    status: { status: "neutral", label: ROUTE_LABELS[decision.route] },
    href: `/agents?job=${encodeURIComponent(decision.id)}`,
  };
}

/** The filters and the matching list. */
function DecisionList({ data }: { data: QueueDecisions }) {
  const [words, setWords] = useState("");
  const { job, route } = useFilters(["job", "route"]);
  const shown = matching(data.decisions, job ?? null, route ?? null, words);
  return (
    <Section title="Stated reasons" aside={`${shown.length} of ${data.decisions.length}`}>
      <input
        className="field"
        type="search"
        aria-label="Search the reasons"
        placeholder="Search the reasons"
        value={words}
        onChange={(event) => setWords(event.target.value)}
      />
      <FilterChips
        groups={[
          { key: "job", label: "Job", options: optionsOf(data.decisions, (d) => d.id) },
          {
            key: "route",
            label: "Route",
            options: optionsOf(
              data.decisions,
              (d) => d.route,
              (v) => (v === "burst" ? "Burst" : "Local"),
            ),
          },
        ]}
      />
      <RowList
        rows={shown.map((decision) => decisionRow(decision))}
        empty="No stated reasons match."
      />
    </Section>
  );
}

/** The Decisions page. */
export default function Decisions() {
  const query = useQueueDecisions();
  return (
    <QueryState query={query}>
      {(data: QueueDecisions) => (
        <Page
          title="Decisions"
          subtitle={`Why the agents took each step, from the timelines of the last ${data.jobs_read} jobs.`}
        >
          <DecisionList data={data} />
        </Page>
      )}
    </QueryState>
  );
}
