/**
 * @file "Ask Atlas": start a draft, a summary or filing suggestions from Quick notes or a note.
 * The job runs on this Mac and can only add a draft; the server picks the persona and the class.
 */
import { ChevronRight, FileText, ListChecks, PenLine, type LucideIcon } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useAction } from "../../api/actions";
import { send } from "../../api/client";
import { useAreas, useVaultRecent, useVaultToday } from "../../api/queries";
import type { JobStart, JobStarted } from "../../api/types";
import { Avatar } from "../../components/Avatar";
import { useOpen } from "../../components/BuildGate";
import { Section } from "../../components/Page";
import { Sheet } from "../../components/Sheet";
import { choiceKey, isQuickNote, JOB_NOTES_MAX, noteChoices, type NoteChoice } from "./words";

type Kind = JobStart["kind"];

interface KindWords {
  icon: LucideIcon;
  title: string;
  /** The title when it is about the open note. */
  about: string;
  ask: string;
  notes: string;
  start: string;
  after: string;
}

const ONLY_A_DRAFT =
  "Atlas works on this Mac and can only add a draft. Your notes stay as they are.";

const KINDS: Record<Kind, KindWords> = {
  triage: {
    icon: ListChecks,
    title: "Suggest where notes go",
    about: "",
    ask: "",
    notes: "Notes to look at",
    start: "Get suggestions",
    after:
      "Atlas suggests an area, a type and a next step for each. Nothing moves until you file it.",
  },
  summarize: {
    icon: FileText,
    title: "Summarize notes",
    about: "Summarize this note",
    ask: "What do you want to know?",
    notes: "Notes to summarize",
    start: "Start the summary",
    after: ONLY_A_DRAFT,
  },
  draft: {
    icon: PenLine,
    title: "Write a draft",
    about: "Write a draft from this note",
    ask: "What should it say?",
    notes: "Notes to use (optional)",
    start: "Start the draft",
    after: ONLY_A_DRAFT,
  },
};

interface PickerProps {
  legend: string;
  choices: NoteChoice[];
  picked: ReadonlySet<string>;
  toggle: (key: string) => void;
}

function NotePicker({ legend, choices, picked, toggle }: PickerProps) {
  const full = picked.size >= JOB_NOTES_MAX;
  if (choices.length === 0) return null;
  return (
    <fieldset className="note-picker">
      <legend>{legend}</legend>
      {choices.map((note) => {
        const key = choiceKey(note);
        return (
          <label key={key} className="row check-row">
            <input
              type="checkbox"
              checked={picked.has(key)}
              disabled={full && !picked.has(key)}
              onChange={() => toggle(key)}
            />
            <span className="grow stack" style={{ ["--gap" as string]: "2px" }}>
              <span>{note.title}</span>
              <span className="muted small">{note.meta}</span>
            </span>
          </label>
        );
      })}
      {full && <p className="muted small">That is the most Atlas can read at once.</p>}
    </fieldset>
  );
}

/** What to ask and about which notes; `null` while the request is not complete. */
function useJob(kind: Kind, choices: NoteChoice[], first: string[]) {
  const [title, setTitle] = useState("");
  const [instructions, setInstructions] = useState("");
  const [picked, setPicked] = useState<ReadonlySet<string>>(() => new Set(first));
  const toggle = (key: string) =>
    setPicked((before) => {
      const after = new Set(before);
      if (!after.delete(key)) after.add(key);
      return after;
    });
  const notes = choices
    .filter((note) => picked.has(choiceKey(note)))
    .map(({ cls, rel }) => ({ cls, rel }));
  const worded = kind === "triage" || Boolean(title.trim() && instructions.trim());
  const ready = worded && (kind === "draft" || notes.length > 0);
  const body: JobStart | null = ready ? { kind, title, instructions, notes } : null;
  return { title, setTitle, instructions, setInstructions, picked, toggle, body };
}

interface FormProps {
  kind: Kind;
  choices: NoteChoice[];
  first: string[];
  done: () => void;
}

function JobForm({ kind, choices, first, done }: FormProps) {
  const words = KINDS[kind];
  const job = useJob(kind, choices, first);
  const start = useAction<JobStarted>({ refresh: ["local-queue"] });
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (await start.run((proof) => send("POST", "/capture/jobs", job.body, proof))) done();
  };
  return (
    <form className="stack note-form" onSubmit={(event) => void submit(event)}>
      {kind !== "triage" && (
        <>
          <label className="note-label">
            Title
            <input
              className="field"
              maxLength={120}
              value={job.title}
              onChange={(event) => job.setTitle(event.target.value)}
            />
          </label>
          <label className="note-label">
            {words.ask}
            <textarea
              className="field"
              rows={3}
              maxLength={4000}
              value={job.instructions}
              onChange={(event) => job.setInstructions(event.target.value)}
            />
          </label>
        </>
      )}
      <NotePicker legend={words.notes} choices={choices} picked={job.picked} toggle={job.toggle} />
      <button type="submit" className="btn primary" disabled={start.busy || !job.body}>
        {words.start}
      </button>
      <p className="muted small">{words.after}</p>
    </form>
  );
}

function Started({ close }: { close: () => void }) {
  return (
    <div className="stack note-form">
      <div className="row note-started">
        <Avatar department="personal" state="thinking" name="Atlas" size={44} />
        <p className="grow" role="status">
          The result shows under Drafts to review on Quick notes when it&apos;s done. You can close
          this.
        </p>
      </div>
      <div className="row wrap">
        <button type="button" className="btn primary" onClick={close}>
          Done
        </button>
        <Link className="btn" to="/agents">
          See Jobs
        </Link>
      </div>
    </div>
  );
}

/** Every note a job can be given, and the quick notes still to file. */
function useChoices(about: NoteChoice | undefined) {
  const open = useOpen("/vault-recent");
  const areas = useAreas().data?.areas;
  const captures = useVaultRecent("captures", open).data?.notes ?? [];
  const drafts = useVaultRecent("drafts", open).data?.notes ?? [];
  const all = noteChoices(about, [...captures, ...drafts], useVaultToday().data, areas);
  // Suggestions name internal areas only, and only internal notes can be filed.
  const toFile = all.filter((note) => note.cls === "internal" && isQuickNote(note.rel));
  return { all, toFile };
}

/** The buttons, and the sheet each opens. `about` is the note whose page this is on. */
export function AskAtlas({ about }: { about?: NoteChoice }) {
  const open = useOpen("/capture/jobs");
  const { all, toFile } = useChoices(about);
  const [kind, setKind] = useState<Kind>("draft");
  const [step, setStep] = useState<"closed" | "form" | "started">("closed");
  if (!open) return null;
  const kinds: Kind[] = about ? ["summarize", "draft"] : ["triage", "summarize", "draft"];
  const shown = kinds.filter((k) => k !== "triage" || toFile.length > 0);
  const close = () => setStep("closed");
  const choices = kind === "triage" ? toFile : all;
  const first = kind === "triage" ? toFile.slice(0, JOB_NOTES_MAX) : about ? [about] : [];
  return (
    <Section title="Ask Atlas">
      <div className="list">
        {shown.map((k) => {
          const Icon = KINDS[k].icon;
          const press = () => {
            setKind(k);
            setStep("form");
          };
          return (
            <button key={k} type="button" className="list-row" onClick={press}>
              <Icon size={18} className="note-ask-icon" aria-hidden="true" />
              <span className="grow row-title">{about ? KINDS[k].about : KINDS[k].title}</span>
              <ChevronRight size={16} className="muted" aria-hidden="true" />
            </button>
          );
        })}
      </div>
      <Sheet
        open={step !== "closed"}
        title={step === "started" ? "Atlas has it" : KINDS[kind].title}
        onClose={close}
      >
        {step === "started" ? (
          <Started close={close} />
        ) : (
          <JobForm
            key={kind}
            kind={kind}
            choices={choices}
            first={first.map(choiceKey)}
            done={() => setStep("started")}
          />
        )}
      </Sheet>
    </Section>
  );
}
