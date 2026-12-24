/**
 * @file Quick notes (the code and the address still say "capture"): a text note from the phone into the vault's captures folder, with the
 * area picked. Beside it, the notes still to file, the drafts to review and what Atlas can do.
 * Restricted notes can't be captured here.
 */
import { useState, type FormEvent } from "react";
import { useAction } from "../api/actions";
import { send } from "../api/client";
import { useAreas } from "../api/queries";
import type { AreasOverview, CaptureRequest, CaptureResult } from "../api/types";
import { Page } from "../components/Page";
import { QueryState } from "../components/QueryState";
import { AskAtlas } from "./capture/AskAtlas";
import { RecentNotes } from "./capture/RecentNotes";

type CaptureClass = CaptureRequest["cls"];

interface PickerProps {
  areas: NonNullable<AreasOverview["destinations"]>;
  area: string;
  setArea: (area: string) => void;
  classes: CaptureClass[];
  cls: CaptureClass;
  setCls: (cls: CaptureClass) => void;
}

function AreaAndClass({ areas, area, setArea, classes, cls, setCls }: PickerProps) {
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
        {classes.map((c) => (
          <option key={c} value={c}>
            {c === "internal" ? "Internal" : "Public"}
          </option>
        ))}
      </select>
    </>
  );
}

/** Manages class and area selection for the capture form. */
function useDestination(areas: NonNullable<AreasOverview["destinations"]>) {
  const classes = (["internal", "public"] as const).filter((c) => areas.some((a) => a.cls === c));
  const [cls, setCls] = useState<CaptureClass>(classes[0] ?? "internal");
  const [area, setArea] = useState(areas.filter((item) => item.cls === cls)[0]?.slug ?? "");

  const options = areas.filter((item) => item.cls === cls);

  const changeClass = (newCls: CaptureClass) => {
    setCls(newCls);
    const first = areas.filter((item) => item.cls === newCls)[0]?.slug ?? "";
    setArea(first);
  };

  const valid = options.some((item) => item.slug === area) && area !== "";

  return { classes, cls, area, options, valid, setArea, changeClass };
}

function CaptureForm({ areas }: { areas: NonNullable<AreasOverview["destinations"]> }) {
  const { classes, cls, area, options, valid, setArea, changeClass } = useDestination(areas);
  const [title, setTitle] = useState("");
  const [text, setText] = useState("");
  const save = useAction<CaptureResult>({
    refresh: ["vault-recent"],
    done: () => "Note saved",
  });

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!valid) return;
    const body: CaptureRequest = { area, cls, title, text };
    const saved = await save.run((proof) => send("POST", "/capture", body, proof));
    if (saved) {
      setTitle("");
      setText("");
    }
  };

  return (
    <form className="card stack" onSubmit={(event) => void submit(event)}>
      {areas.length === 0 && <p className="list empty">The vault has no areas yet.</p>}
      {areas.length > 0 && (
        <AreaAndClass
          areas={options}
          area={area}
          setArea={setArea}
          classes={classes}
          cls={cls}
          setCls={changeClass}
        />
      )}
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
      <button type="submit" className="btn primary" disabled={save.busy || !text.trim() || !valid}>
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
            {(overview) => <CaptureForm areas={overview.destinations ?? []} />}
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
