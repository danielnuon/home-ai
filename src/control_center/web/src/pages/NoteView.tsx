/**
 * @file NoteView: one note opened read-only, rendered with the safe Markdown renderer.
 *
 * Read-only by design. The vault is read-only in Brain except Capture.
 */
import { useNote } from "../api/queries";
import type { NoteView } from "../api/types";
import { Page, Section } from "../components/Page";
import { QueryState } from "../components/QueryState";
import { Markdown } from "../components/Markdown";
import { useParams } from "react-router-dom";

/** Format a front-matter key as a display label: "next_action" -> "Next action". */
function frontLabel(key: string): string {
  return key.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

/** The NoteView page. */
export default function NoteView() {
  const { cls = "", "*": rel = "" } = useParams();
  const query = useNote(cls, rel);

  return (
    <QueryState<NoteView> query={query}>
      {(data) => (
        <Page title={data.title}>
          <Section>
            <dl>
              {Object.entries(data.front)
                .filter(([key]) => key !== "type")
                .map(([key, value]) => (
                  <div key={key} className="row">
                    <dt>{frontLabel(key)}</dt>
                    <dd>{value}</dd>
                  </div>
                ))}
            </dl>
          </Section>
          <Section>
            <Markdown text={data.body} />
          </Section>
          {data.editor_url && (
            <Section>
              <a href={data.editor_url} rel="noreferrer">
                Open in editor
              </a>
            </Section>
          )}
          <Section>
            <span className={`chip ${data.cls}`}>{data.cls}</span>
          </Section>
        </Page>
      )}
    </QueryState>
  );
}
