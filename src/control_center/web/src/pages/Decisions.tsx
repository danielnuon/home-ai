/**
 * @file Decisions: critical decisions the platform made, open ones first (design: Decisions;
 * spec 11.9).
 */
import { useAction } from "../api/actions";
import { send } from "../api/client";
import { useDecisions } from "../api/queries";
import type { CriticalDecision } from "../api/types";
import { DecisionCard } from "../components/DecisionCard";
import { Page, Section } from "../components/Page";
import { QueryState } from "../components/QueryState";
import { Reflow, ReflowItem } from "../components/Reflow";

/** A past decision, with Reopen for a vetoed one. */
function PastDecision({ decision }: { decision: CriticalDecision }) {
  const reopen = useAction<CriticalDecision>({
    refresh: ["decisions"],
    done: () => `Reopened ${decision.id}`,
  });
  return (
    <div className="list-row">
      <span className="mono small">{decision.id}</span>
      <span className="grow stack" style={{ ["--gap" as string]: "2px" }}>
        <span className="row-title">{decision.title}</span>
        <span className="muted small">
          {decision.decided_on} · {decision.status.replace("_", " ")}
        </span>
      </span>
      {decision.status === "vetoed" && (
        <button
          type="button"
          className="btn compact"
          disabled={reopen.busy}
          onClick={() =>
            reopen.run((proof) =>
              send("POST", `/decisions/${decision.id}/reopen`, undefined, proof),
            )
          }
        >
          Reopen
        </button>
      )}
    </div>
  );
}

/** The Decisions page. */
export default function Decisions() {
  const query = useDecisions();
  return (
    <Page
      title="Decisions"
      subtitle="Choices Brain made for the platform. Each one counts down; you can veto any of them."
    >
      <QueryState query={query}>
        {(decisions) => (
          <>
            <Section title="Open">
              <Reflow>
                {decisions
                  .filter((decision) => decision.open)
                  .map((decision) => (
                    <ReflowItem key={decision.id}>
                      <DecisionCard decision={decision} full />
                    </ReflowItem>
                  ))}
                {!decisions.some((decision) => decision.open) && (
                  <ReflowItem key="empty">
                    <p className="card empty">No open decisions. New ones appear on Today too.</p>
                  </ReflowItem>
                )}
              </Reflow>
            </Section>
            <Section title="Earlier">
              <div className="list">
                <Reflow>
                  {decisions
                    .filter((decision) => !decision.open)
                    .map((decision) => (
                      // Acknowledged but still vetoable, whether waiting or already in effect: keep
                      // the card, so the Veto button stays within reach (spec 7.2, Decisions).
                      <ReflowItem key={`${decision.id}-${decision.vetoable ? "card" : "row"}`}>
                        {decision.vetoable ? (
                          <DecisionCard decision={decision} />
                        ) : (
                          <PastDecision decision={decision} />
                        )}
                      </ReflowItem>
                    ))}
                </Reflow>
              </div>
            </Section>
          </>
        )}
      </QueryState>
    </Page>
  );
}
