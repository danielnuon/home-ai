/** @file Finished, failed or deleted pictures as a grid; each opens its sheet. */
import { ImageOff } from "lucide-react";
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import type { Picture } from "../../api/types";
import { fileOf } from "./words";

/** The picture, or a quiet tile when there is none to show. */
export function PictureImage({ picture }: { picture: Picture }) {
  const [broken, setBroken] = useState(false);
  if (broken || picture.status !== "done" || picture.deleted !== null) {
    return (
      <span className="picture-none">
        <ImageOff size={20} aria-hidden="true" />
      </span>
    );
  }
  return (
    <img
      src={fileOf(picture)}
      alt={picture.prompt}
      loading="lazy"
      onError={() => setBroken(true)}
    />
  );
}

/** The grid. A tile without an image shows its words instead. */
export function Gallery({ pictures }: { pictures: Picture[] }) {
  const show = useSearchParams()[0].get("show");
  const link = (id: string) =>
    `/media?${new URLSearchParams({ ...(show ? { show } : {}), picture: id })}`;
  return (
    <ul className="gallery">
      {pictures.map((picture) => (
        <li key={picture.id}>
          <Link to={link(picture.id)} className="picture" aria-label={picture.prompt}>
            {picture.status === "done" && picture.deleted === null ? (
              <PictureImage picture={picture} />
            ) : (
              <span className="picture-none small">{picture.prompt}</span>
            )}
          </Link>
        </li>
      ))}
    </ul>
  );
}
