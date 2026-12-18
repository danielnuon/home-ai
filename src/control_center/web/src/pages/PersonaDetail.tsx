/**
 * @file PersonaDetail: one persona's limits and its prompt, read-only (decision 258).
 */
import { useParams } from "react-router-dom";
import { usePersona } from "../api/queries";
import type { PersonaDetail as Detail } from "../api/types";
import { Markdown } from "../components/Markdown";
import { Page, Section } from "../components/Page";
import { QueryState } from "../components/QueryState";
import { CLASS_LABELS, personaLine } from "./Personas";

/** The persona's limits as label and value pairs. */
export function limits(persona: Detail): [string, string][] {
  return [
    ["Profile", persona.profile],
    ["Highest class", CLASS_LABELS[persona.class_max]],
    ["Model family", persona.model_family],
    ["Burst lane", persona.burst ? "Allowed for public jobs" : "Local only"],
    ["Context cap", persona.context_cap ? `${persona.context_cap} tokens` : "Family default"],
  ];
}

/** One persona opened. */
function PersonaPage({ persona }: { persona: Detail }) {
  return (
    <Page title={persona.name} subtitle={personaLine(persona)}>
      <Section title="Limits">
        <div className="card stack">
          {limits(persona).map(([label, value]) => (
            <div key={label} className="row">
              <span className="muted grow">{label}</span>
              <span>{value}</span>
            </div>
          ))}
        </div>
      </Section>
      <Section title="Tools it may call" aside={`${persona.grants.length}`}>
        <p className="card mono small" aria-label="Tools">
          {persona.grants.join(" · ")}
        </p>
      </Section>
      <Section title="Prompt">
        <div className="card">
          <Markdown text={persona.prompt} />
        </div>
      </Section>
    </Page>
  );
}

/** The persona page for the id in the address. */
export default function PersonaDetail() {
  const { id = "" } = useParams();
  const query = usePersona(id);
  return (
    <QueryState query={query}>{(persona: Detail) => <PersonaPage persona={persona} />}</QueryState>
  );
}
