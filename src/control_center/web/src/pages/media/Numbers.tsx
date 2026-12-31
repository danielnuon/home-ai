/** @file Media at a glance: the queue and the library as eight tiles that open what they count. */
import type { MediaPage } from "../../api/types";
import { NumberTiles } from "../../components/NumberTiles";

/** A size with one digit below ten: "0.1", "212". */
const size = (gb: number) => (gb < 10 ? gb.toFixed(1) : `${Math.round(gb)}`);

const minutes = (seconds: number | null) =>
  seconds === null
    ? { value: "–" }
    : { value: `~${Math.max(1, Math.round(seconds / 60))}`, unit: "min" };

/** The card. */
export function MediaNumbers({ media }: { media: MediaPage }) {
  const making = media.queue.filter((picture) => picture.status === "running").length;
  const waiting = media.queue.length - making;
  const queue = "/media?show=queue";
  return (
    <nav className="card jobs-numbers" aria-label="At a glance">
      <NumberTiles
        name="Queue"
        cells={[
          {
            to: queue,
            label: "Making",
            value: `${making}`,
            tone: making ? "status-in_progress" : "",
          },
          { to: queue, label: "Waiting", value: `${waiting}` },
          {
            to: "/media?show=failed",
            label: "Failed",
            value: `${media.failed.length}`,
            tone: media.failed.length ? "status-problem" : "",
          },
          {
            to: queue,
            label: "Time left",
            ...minutes(media.queue.length ? media.seconds_left : 0),
          },
        ]}
      />
      <NumberTiles
        name="Library"
        cells={[
          {
            to: "/media?show=all",
            label: "This week",
            value: `${media.this_week}`,
            tone: media.this_week ? "status-healthy" : "",
          },
          { to: "/media?show=all", label: "Pictures", value: `${media.total}` },
          { to: "/media?show=all", label: "Used", value: size(media.used_gb), unit: "GB" },
          {
            to: "/system",
            label: "Free",
            ...(media.free_gb === null
              ? { value: "–" }
              : { value: size(media.free_gb), unit: "GB" }),
          },
        ]}
      />
    </nav>
  );
}
