/** @file The pictures being made and waiting, in the order they are made. */
import { Hourglass, LoaderCircle, X } from "lucide-react";
import { useAction } from "../../api/actions";
import { send } from "../../api/client";
import type { MediaPage } from "../../api/types";
import { Section } from "../../components/Page";
import { changePath, queueWords } from "./words";

/** The list; a waiting picture can be cancelled, one being made can't. */
export function Queue({ media }: { media: MediaPage }) {
  const cancel = useAction<MediaPage>({ refresh: ["media"], done: () => "Cancelled" });
  return (
    <Section title="Queue" aside={`${media.queue.length} of ${media.max_waiting}`}>
      {media.queue.length === 0 ? (
        <p className="list empty">Nothing is waiting.</p>
      ) : (
        <ul className="list">
          {media.queue.map((picture, index) => (
            <li key={picture.id} className="list-row">
              {picture.status === "running" ? (
                <LoaderCircle size={20} className="status-in_progress" aria-hidden="true" />
              ) : (
                <Hourglass size={20} className="muted" aria-hidden="true" />
              )}
              <span className="grow stack" style={{ ["--gap" as string]: "2px" }}>
                <span className="row-title">{picture.prompt}</span>
                <span className="muted small">{queueWords(media, index)}</span>
              </span>
              {picture.status === "queued" && (
                <button
                  type="button"
                  className="btn ghost icon"
                  aria-label={`Cancel ${picture.prompt}`}
                  disabled={cancel.busy}
                  onClick={() =>
                    void cancel.run(() => send("POST", changePath(picture.id, "cancel")))
                  }
                >
                  <X size={18} aria-hidden="true" />
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}
