/**
 * @file NoteView: one vault note opened read-only, rendered with the safe Markdown renderer.
 *
 * The text is read-only in Brain. A quick note can be filed here, and Atlas can be asked about
 * any public or internal note. The body goes through the
 * same renderer as chat replies (PR 154), which never builds HTML from the text.
 */
import { useParams } from "react-router-dom";
import { useNote } from "../api/queries";
import type { NoteView as Note } from "../api/types";
import { Markdown } from "../components/Markdown";
import { Page, Section } from "../components/Page";
import { QueryState } from "../components/QueryState";
import { AskAtlas } from "./capture/AskAtlas";
import { FileNote } from "./capture/FileNote";
import { isQuickNote } from "./capture/words";

const CLASS_WORD: Record<Note["cls"], string> = {
  public: "Public",
  internal: "Internal",
  restricted: "Restricted",
};

/** Editors the "Open in editor" link may hand the note to; anything else shows no link. */
const EDITOR_SCHEMES = ["obsidian:", "vscode:", "txmt:", "bbedit:", "file:"];

/** A front matter key as words: "next_action" becomes "Next action". */
export function frontLabel(key: string): string {
  const words = key.replace(/_/g, " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/** The editor link, or null when it is missing or not one of the known editor schemes. */
export function editorHref(url: string | null): string | null {
  if (!url) return null;
  const lower = url.trim().toLowerCase();
  return EDITOR_SCHEMES.some((scheme) => lower.startsWith(scheme)) ? url.trim() : null;
}

function NoteBody({ note }: { note: Note }) {
  const fields = Object.entries(note.front).filter(([key]) => key !== "type");
  const editor = editorHref(note.editor_url);
  return (
    <Page
      title={note.title}
      subtitle={`${CLASS_WORD[note.cls]} · ${note.rel}${isQuickNote(note.rel) ? "" : " · read-only"}`}
      actions={
        editor ? (
          <a className="button" href={editor} rel="noreferrer">
            Open in editor
          </a>
        ) : undefined
      }
    >
      <div className="note-columns">
        <div className="stack">
          {fields.length > 0 && (
            <Section title="Details">
              <dl className="card stack">
                {fields.map(([key, value]) => (
                  <div key={key} className="row">
                    <dt className="muted">{frontLabel(key)}</dt>
                    <dd>{value}</dd>
                  </div>
                ))}
              </dl>
            </Section>
          )}
          <Section title="Note">
            <div className="card">
              <Markdown text={note.body} />
            </div>
          </Section>
        </div>
        <div className="stack">
          <FileNote key={note.rel} note={note} />
          {note.cls !== "restricted" && (
            <AskAtlas
              key={`ask ${note.rel}`}
              about={{ cls: note.cls, rel: note.rel, title: note.title, meta: "This note" }}
            />
          )}
        </div>
      </div>
    </Page>
  );
}

/** The note page: `/notes/<class>/<path>`. */
export default function NoteView() {
  const { cls = "", "*": rel = "" } = useParams();
  const query = useNote(cls, rel);
  const unlockPath = cls === "restricted" ? `/notes/restricted/${rel}` : undefined;
  return (
    <QueryState query={query} unlockPath={unlockPath}>
      {(note) => <NoteBody note={note} />}
    </QueryState>
  );
}
