/**
 * @file Filing a quick note from its own page: what it is, its area and a due date. The server
 * moves it; this page then follows the note to its new place and offers the next one.
 */
import { useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useAction } from "../../api/actions";
import { send } from "../../api/client";
import { useAreas, useVaultRecent } from "../../api/queries";
import type { AreaCard, FileCaptureRequest, FileCaptureResult, NoteView } from "../../api/types";
import { useOpen } from "../../components/BuildGate";
import { Segmented } from "../../components/Controls";
import { Section } from "../../components/Page";
import { dueLabel } from "../AreaDetail";
import { areaName, isQuickNote, noteLink } from "./words";

type Kind = FileCaptureRequest["kind"];

const KINDS: readonly { value: Kind; label: string }[] = [
  { value: "note", label: "Note" },
  { value: "task", label: "Task" },
  { value: "project", label: "Project" },
];

const AFTER: Record<Kind, string> = {
  note: "It moves to your notes.",
  task: "It shows on Today when it is due soon.",
  project: "It joins the area's open projects.",
};

/** Sends the filing, then opens the note where it is now. */
function useFiling(note: NoteView) {
  const navigate = useNavigate();
  const filing = useAction<FileCaptureResult>({
    refresh: ["vault-recent", "areas", "vault-today"],
  });
  const file = async (choice: Pick<FileCaptureRequest, "kind" | "area" | "due">) => {
    const body: FileCaptureRequest = { cls: "internal", rel: note.rel, ...choice };
    const filed = await filing.run((proof) => send("POST", "/capture/file", body, proof));
    if (filed) void navigate(noteLink(filed), { replace: true, state: { filed: true } });
  };
  return { file, busy: filing.busy };
}

function FileForm({ note, areas }: { note: NoteView; areas: AreaCard[] }) {
  const [kind, setKind] = useState<Kind>("task");
  const [picked, setPicked] = useState(note.front.area ?? "");
  const [due, setDue] = useState("");
  const { file, busy } = useFiling(note);
  const area = areas.some((a) => a.slug === picked) ? picked : (areas[0]?.slug ?? "");
  const submit = (event: FormEvent) => {
    event.preventDefault();
    void file({ kind, area, due: kind === "note" || !due ? null : due });
  };
  return (
    <form className="card stack note-form" onSubmit={submit}>
      <Segmented label="File it as" value={kind} onChange={setKind} options={KINDS} />
      <label className="note-label">
        Area
        <select
          className="field select"
          value={area}
          onChange={(event) => setPicked(event.target.value)}
        >
          {areas.map((a) => (
            <option key={a.slug} value={a.slug}>
              {a.name}
            </option>
          ))}
        </select>
      </label>
      {kind !== "note" && (
        <label className="note-label">
          Due (optional)
          <input
            className="field"
            type="date"
            value={due}
            onChange={(event) => setDue(event.target.value)}
          />
        </label>
      )}
      <button type="submit" className="btn primary" disabled={busy || !area}>
        File as a {kind}
      </button>
      <p className="muted small">{AFTER[kind]} Filing can&apos;t be undone here.</p>
    </form>
  );
}

/** What the note became, and where to go next. */
function Filed({ note, areas }: { note: NoteView; areas: AreaCard[] | undefined }) {
  const recent = useVaultRecent("captures", useOpen("/vault-recent")).data?.notes ?? [];
  // The list can name this note for a few seconds more; filing keeps the file's name.
  const name = note.rel.split("/").at(-1);
  const next = recent.find((n) => n.cls === "internal" && n.rel !== `captures/${name}`);
  const area = note.front.area ?? "";
  const due = dueLabel(note.front.due ?? null);
  return (
    <Section title="Filed">
      <div className="card stack">
        <p role="status">
          This is now a {note.front.type} in {areaName(area, areas)}
          {due && `, ${due}`}.
        </p>
        <div className="row wrap">
          <Link className="btn primary" to={next ? noteLink(next) : "/capture"}>
            {next ? "Next note" : "Back to Quick notes"}
          </Link>
          <Link className="btn" to={`/areas/${area}`}>
            Open {areaName(area, areas)}
          </Link>
        </div>
      </div>
    </Section>
  );
}

/** The filing form on a quick note, what happened after it, or nothing on any other note. */
export function FileNote({ note }: { note: NoteView }) {
  const open = useOpen("/capture/file");
  const areas = useAreas().data?.areas;
  const state = useLocation().state as { filed?: boolean } | null;
  if (!open) return null;
  if (!isQuickNote(note.rel)) return state?.filed ? <Filed note={note} areas={areas} /> : null;
  if (note.cls !== "internal") {
    return (
      <Section title="File it">
        <p className="card muted">Brain can&apos;t file public notes yet.</p>
      </Section>
    );
  }
  if (!areas) return null;
  return (
    <Section title="File it">
      <FileForm note={note} areas={areas.filter((a) => a.cls === "internal")} />
    </Section>
  );
}
