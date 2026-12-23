/**
 * @file Quick notes (the code and the address still say "capture"): a text note from the phone into the vault's captures folder, with the
 * area picked. Beside it, the notes still to file, the drafts to review and what Atlas can do.
 * Restricted notes can't be captured here.
 */
import { useState, type FormEvent } from "react";
import { useAction } from "../api/actions";
import { send } from "../api/client";
import { useAreas } from "../api/queries";
import type { AreaCard, CaptureRequest, CaptureResult } from "../api/types";
import { Page } from "../components/Page";
import { QueryState } from "../components/QueryState";
import { AskAtlas } from "./capture/AskAtlas";
import { RecentNotes } from "./capture/RecentNotes";

type CaptureClass = CaptureRequest["cls"];

interface PickerProps {
  areas: AreaCard[];
  area: string;
  setArea: (area: string) => void;
  cls: CaptureClass;
  setCls: (cls: CaptureClass) => void;
}

function AreaAndClass({ areas, area, setArea, cls, setCls }: PickerProps) {
  return (
    <>
      <select
        className="field select"
        aria-label="Area"
        value={area}
        onChange={(event) => setArea(event.target.value)}
      >
        {areas.map((a) => (
          <option key={a.slug} value={a.slug}>
            {a.name}
          </option>
        ))}
      </select>
      <select
        className="field select"
        aria-label="Class"
        value={cls}
        onChange={(event) => setCls(event.target.value === "public" ? "public" : "internal")}
      >
        <option value="internal">Internal</option>
        <option value="public">Public</option>
      </select>
    </>
  );
}

function CaptureForm({ areas }: { areas: AreaCard[] }) {
  const [area, setArea] = useState(areas[0]?.slug ?? "");
  const [cls, setCls] = useState<CaptureClass>("internal");
  const [title, setTitle] = useState("");
  const [text, setText] = useState("");
  const save = useAction<CaptureResult>({
    refresh: ["vault-recent"],
    done: () => "Note saved",
  });

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const body: CaptureRequest = { area, cls, title, text };
    const saved = await save.run((proof) => send("POST", "/capture", body, proof));
    if (saved) {
      setTitle("");
      setText("");
    }
  };

  if (areas.length === 0) return <p className="list empty">The vault has no areas yet.</p>;
  return (
    <form className="card stack" onSubmit={(event) => void submit(event)}>
      <AreaAndClass areas={areas} area={area} setArea={setArea} cls={cls} setCls={setCls} />
      <input
        className="field"
        aria-label="Title"
        placeholder="Title (optional)"
        maxLength={120}
        value={title}
        onChange={(event) => setTitle(event.target.value)}
      />
      <textarea
        className="field"
        rows={5}
        aria-label="Text"
        placeholder="What do you want to remember?"
        maxLength={10000}
        required
        value={text}
        onChange={(event) => setText(event.target.value)}
      />
      <button type="submit" className="btn primary" disabled={save.busy || !text.trim() || !area}>
        Save note
      </button>
    </form>
  );
}

/** The Quick notes page. */
export default function Capture() {
  const areas = useAreas();
  return (
    <Page
      title="Quick notes"
      subtitle="Write something down now. It is saved in your vault, to file later."
    >
      <div className="note-columns">
        <div className="stack">
          <QueryState query={areas}>
            {(overview) => <CaptureForm areas={overview.areas} />}
          </QueryState>
        </div>
        <div className="stack">
          <RecentNotes />
          <AskAtlas />
        </div>
      </div>
    </Page>
  );
}
