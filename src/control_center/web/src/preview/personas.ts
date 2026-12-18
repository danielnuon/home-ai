/**
 * @file Personas in the preview: two sample persona files (decision 258). The installed Brain
 * reads the release's persona folder.
 */
import type { PersonaDetail, PersonasOverview } from "../api/types";
import { notFound } from "./errors";

const PERSONAS: PersonaDetail[] = [
  {
    id: "arc-1-blueprint",
    name: "Blueprint",
    profile: "P07",
    class_max: "internal",
    model_family: "REASON",
    burst: false,
    context_cap: null,
    grants: ["docs.create", "fs.list", "fs.read", "git.diff"],
    prompt: "You are Blueprint, the Software Architect.\n\nWork only on the task you were given.",
  },
  {
    id: "eng-1-bolt",
    name: "Bolt",
    profile: "P03",
    class_max: "public",
    model_family: "CODE",
    burst: true,
    context_cap: 32768,
    grants: ["fs.patch", "fs.read", "git.commit"],
    prompt: "You are Bolt, a backend engineer.\n\nWrite the code the spec asks for, with tests.",
  },
];

/** Every sample persona, without prompts. */
export function personasOverview(): PersonasOverview {
  const personas = PERSONAS.map((p) => {
    const card: Partial<PersonaDetail> = { ...p };
    delete card.prompt;
    return card as PersonasOverview["personas"][number];
  });
  return { personas, unreadable: [] };
}

/** One sample persona with its prompt. */
export function persona(id: string): PersonaDetail {
  const found = PERSONAS.find((p) => p.id === id);
  if (!found) throw notFound("No such persona.");
  return found;
}
