/**
 * @file Media: pictures made on this Mac. The numbers, a box to ask for one, the queue and the
 * finished pictures; a picture opens in a sheet. `?show=` opens a full list of its own.
 */
import { ChevronRight, Trash2 } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { useMedia } from "../api/queries";
import type { MediaPage } from "../api/types";
import { Page, Section } from "../components/Page";
import { QueryState } from "../components/QueryState";
import { Gallery } from "./media/Gallery";
import { MakePicture } from "./media/MakePicture";
import { MediaNumbers } from "./media/Numbers";
import { PictureSheet } from "./media/PictureSheet";
import { Queue } from "./media/Queue";
import { SHOWN_FIRST } from "./media/words";

const LISTS = {
  all: { title: "Pictures", none: "No pictures yet." },
  failed: { title: "Failed pictures", none: "None failed in the last seven days." },
  deleted: { title: "Recently deleted", none: "Nothing was deleted in the last 30 days." },
} as const;
type ListName = keyof typeof LISTS;

const isList = (value: string | null): value is ListName => value !== null && value in LISTS;

/** One list on its own: every picture, the failed ones or the deleted ones. */
function OneList({ view, media }: { view: ListName; media: MediaPage }) {
  const pictures = { all: media.pictures, failed: media.failed, deleted: media.deleted }[view];
  const { title, none } = LISTS[view];
  const more = view === "all" && media.total > pictures.length;
  return (
    <Page title={title} subtitle={more ? `The newest ${pictures.length} of ${media.total}` : ""}>
      {pictures.length ? <Gallery pictures={pictures} /> : <p className="list empty">{none}</p>}
    </Page>
  );
}

/** The whole page: numbers, ask, queue, newest pictures. */
function Overview({ media }: { media: MediaPage }) {
  return (
    <Page title="Media" subtitle="Pictures made on this Mac.">
      {!media.available && <p className="card">{media.problem}</p>}
      <MediaNumbers media={media} />
      <div className="media-columns">
        <MakePicture media={media} />
        <Queue media={media} />
      </div>
      <Section
        title="Pictures"
        to={media.total ? { path: "/media?show=all", label: `All ${media.total}` } : undefined}
      >
        {media.pictures.length ? (
          <Gallery pictures={media.pictures.slice(0, SHOWN_FIRST)} />
        ) : (
          <p className="list empty">{LISTS.all.none}</p>
        )}
        {media.deleted.length > 0 && (
          <div className="list">
            <Link to="/media?show=deleted" className="list-row">
              <Trash2 size={18} className="muted" aria-hidden="true" />
              <span className="grow">Recently deleted</span>
              <span className="muted small">{media.deleted.length}</span>
              <ChevronRight size={16} className="muted" aria-hidden="true" />
            </Link>
          </div>
        )}
      </Section>
    </Page>
  );
}

/** What the address asks for: one list, the queue, or the whole page. */
function View({ show, media }: { show: string | null; media: MediaPage }) {
  if (isList(show)) return <OneList view={show} media={media} />;
  if (show !== "queue") return <Overview media={media} />;
  return (
    <Page title="Queue" subtitle="Pictures being made and waiting.">
      <Queue media={media} />
    </Page>
  );
}

/** The Media page. */
export default function Media() {
  const media = useMedia();
  const show = useSearchParams()[0].get("show");
  return (
    <QueryState query={media}>
      {(page) => (
        <>
          <View show={show} media={page} />
          <PictureSheet media={page} />
        </>
      )}
    </QueryState>
  );
}
