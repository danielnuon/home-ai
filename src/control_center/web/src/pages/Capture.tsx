/**
 * @file Capture: a quick text note from the phone into the vault's captures folder, with the
 * area picked. The vault is read-only in Brain except Capture.
 */
import { NotebookPen } from "lucide-react";
import { useState, type FormEvent } from "react";
import { useAction } from "../api/actions";
import { send } from "../api/client";
import { useAreas } from "../api/queries";
import type { CaptureRequest, CaptureResult } from "../api/schema";
import { Page, Section } from "../components/Page";
import { QueryState } from "../components/QueryState";

/** The Capture page: pick an area, choose a class, add a title and text, then save. */
export default function Capture() {
  const areas = useAreas();
  const [area, setArea] = useState("");
  const [cls, setCls] = useState<"internal" | "public">("internal");
  const [title, setTitle] = useState("");
  const [text, setText] = useState("");

  const save = useAction<CaptureResult>({
    done: (result) => `Saved to ${result.cls}/${result.rel}`,
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const body: CaptureRequest = { area, cls, title, text };
    void save.run((proof) => send("POST", "/capture", body, proof));
  };

  return (
    <Page title="Capture" icon={NotebookPen}>
      <Section title="Capture">
        <p className="small muted">
          Saved as a new note in the vault's captures folder. A triage job can suggest where to
          file it.
        </p>
        <QueryState query={areas} />
        <form className="card stack" onSubmit={submit}>
          <select
            className="field select"
            aria-label="Area"
            value={area}
            onChange={(event) => setArea(event.target.value)}
          >
            <option value="">Pick an area</option>
            {areas.data?.areas.map((a) => (
              <option key={a.slug} value={a.slug}>
                {a.name}
              </option>
            ))}
          </select>
          <select
            className="field select"
            aria-label="Class"
            value={cls}
            onChange={(event) => setCls(event.target.value as "internal" | "public")}
          >
            <option value="internal">Internal</option>
            <option value="public">Public</option>
          </select>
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
            placeholder="Text"
            maxLength={10000}
            required
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
          <button
            type="submit"
            className="btn primary"
            disabled={save.busy || !text.trim()}
          >
            Save capture
          </button>
        </form>
      </Section>
    </Page>
  );
}
