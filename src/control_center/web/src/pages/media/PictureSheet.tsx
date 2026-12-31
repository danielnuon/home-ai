/** @file One picture: how it was made, make another, save it, delete it or put it back. */
import { Download, RefreshCw, RotateCcw, Trash2 } from "lucide-react";
import { useSearchParams } from "react-router-dom";
import { useAction } from "../../api/actions";
import { send } from "../../api/client";
import type { MediaPage, Picture, PictureRequest } from "../../api/types";
import { Sheet } from "../../components/Sheet";
import { PictureImage } from "./Gallery";
import {
  changePath,
  daysLeft,
  fileOf,
  findPicture,
  madeWords,
  pictureTitle,
  shapeOf,
} from "./words";

/** What is known about it. */
function Facts({ picture }: { picture: Picture }) {
  const facts = [
    [picture.status === "failed" ? "Tried" : "Made", madeWords(picture)],
    ["Size", `${picture.width} × ${picture.height}`],
    ...(picture.seed === null ? [] : [["Seed", `${picture.seed}`]]),
    ["Asked by", picture.asked_by === "owner" ? "You" : picture.asked_by],
  ];
  return (
    <dl className="list picture-facts">
      {facts.map(([name, value]) => (
        <div key={name} className="list-row">
          <dt className="grow">{name}</dt>
          <dd className="muted">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

/** The buttons for a picture that isn't deleted. */
function Keep({ picture, onDeleted }: { picture: Picture; onDeleted: () => void }) {
  const make = useAction<MediaPage>({ refresh: ["media"], done: () => "Added to the queue" });
  const back = useAction<MediaPage>({ refresh: ["media"] });
  const remove = useAction<MediaPage>({
    refresh: ["media"],
    done: () => ({
      message: "Picture deleted",
      undo: () => void back.run(() => send("POST", changePath(picture.id, "restore"))),
    }),
  });
  const again: PictureRequest = { prompt: picture.prompt, shape: shapeOf(picture) };
  const drop = async () => {
    if (await remove.run(() => send("POST", changePath(picture.id, "delete")))) onDeleted();
  };
  return (
    <>
      <div className="row picture-actions">
        <button
          type="button"
          className="btn grow"
          disabled={make.busy}
          onClick={() => void make.run(() => send("POST", "/media/pictures", again))}
        >
          <RefreshCw size={16} aria-hidden="true" />
          {picture.status === "failed" ? "Try again" : "Make another"}
        </button>
        {picture.status === "done" && (
          <a className="btn grow" href={fileOf(picture)} download={`${picture.id}.png`}>
            <Download size={16} aria-hidden="true" /> Save
          </a>
        )}
      </div>
      <button
        type="button"
        className="btn destructive"
        disabled={remove.busy}
        onClick={() => void drop()}
      >
        <Trash2 size={16} aria-hidden="true" /> Delete
      </button>
      <p className="muted small">Deleted pictures stay in Recently deleted for 30 days.</p>
    </>
  );
}

/** Put a deleted picture back. */
function PutBack({ picture, onBack }: { picture: Picture; onBack: () => void }) {
  const back = useAction<MediaPage>({ refresh: ["media"], done: () => "Picture put back" });
  const days = daysLeft(picture.deleted ?? "");
  const restore = async () => {
    if (await back.run(() => send("POST", changePath(picture.id, "restore")))) onBack();
  };
  return (
    <>
      <button
        type="button"
        className="btn primary"
        disabled={back.busy}
        onClick={() => void restore()}
      >
        <RotateCcw size={16} aria-hidden="true" /> Put back
      </button>
      <p className="muted small">
        {days === 1 ? "Goes for good in 1 day." : `Goes for good in ${days} days.`}
      </p>
    </>
  );
}

/** The sheet for `?picture=`; closed when the id names no picture. */
export function PictureSheet({ media }: { media: MediaPage }) {
  const [params, setParams] = useSearchParams();
  const picture = findPicture(media, params.get("picture"));
  const close = () =>
    setParams((now) => {
      now.delete("picture");
      return now;
    });
  return (
    <Sheet
      open={picture !== undefined}
      title={picture ? pictureTitle(picture) : ""}
      onClose={close}
    >
      {picture && (
        <div className="stack">
          <div className="picture picture-large">
            <PictureImage picture={picture} />
          </div>
          <p>{picture.prompt}</p>
          {picture.error && <p className="status-problem">{picture.error}</p>}
          <Facts picture={picture} />
          {picture.deleted === null ? (
            <Keep picture={picture} onDeleted={close} />
          ) : (
            <PutBack picture={picture} onBack={close} />
          )}
        </div>
      )}
    </Sheet>
  );
}
