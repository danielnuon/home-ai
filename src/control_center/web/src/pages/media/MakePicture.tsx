/** @file The box that asks for a picture: what it shows and its shape. */
import { useState, type FormEvent } from "react";
import { useAction } from "../../api/actions";
import { send } from "../../api/client";
import type { MediaPage, PictureRequest } from "../../api/types";
import { Segmented } from "../../components/Controls";
import { WORDS_MAX } from "./words";

const SHAPES = [
  { value: "square", label: "Square" },
  { value: "wide", label: "Wide" },
  { value: "tall", label: "Tall" },
] as const;

/** The form. The words stay in the box when the server refuses them. */
export function MakePicture({ media }: { media: MediaPage }) {
  const [prompt, setPrompt] = useState("");
  const [shape, setShape] = useState<PictureRequest["shape"]>("wide");
  const make = useAction<MediaPage>({ refresh: ["media"], done: () => "Added to the queue" });
  const full = media.queue.length >= media.max_waiting;

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const body: PictureRequest = { prompt: prompt.trim(), shape };
    if (await make.run(() => send("POST", "/media/pictures", body))) setPrompt("");
  };

  return (
    <form className="card stack" onSubmit={(event) => void submit(event)}>
      <label htmlFor="picture-words" className="row-title">
        Make a picture
      </label>
      <textarea
        id="picture-words"
        className="field"
        rows={3}
        placeholder="Describe it"
        maxLength={WORDS_MAX}
        value={prompt}
        onChange={(event) => setPrompt(event.target.value)}
      />
      <div className="row wrap">
        <Segmented label="Shape" value={shape} options={SHAPES} onChange={setShape} />
        <button
          type="submit"
          className="btn primary grow"
          disabled={make.busy || !prompt.trim() || full || !media.available}
        >
          Make it
        </button>
      </div>
      <p className="muted small">
        {full
          ? "The queue is full. Wait for one to finish, or cancel one."
          : "Made on this Mac, free. Pictures wait until no coding job is running."}
      </p>
    </form>
  );
}
