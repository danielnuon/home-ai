/**
 * @file The last 24 hours of jobs, hour by hour (decision 230). Press or drag along the bars to pick
 * an hour; the row under them says what happened then and opens those jobs.
 */
import { ChevronRight } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import type { QueueHour } from "../../api/types";

const total = (activity: QueueHour[], key: "finished" | "failed") =>
  activity.reduce((sum, hour) => sum + hour[key], 0);

/** The chart's totals in words. */
function ActivityLegend({ activity }: { activity: QueueHour[] }) {
  const parts = [
    { key: "finished" as const, words: "Passed checks", color: "var(--data-1)" },
    { key: "failed" as const, words: "Failed tries", color: "var(--clay-fill)" },
  ];
  return (
    <div className="activity-legend small">
      {parts.map(({ key, words, color }) => (
        <span key={key}>
          <span className="swatch" style={{ background: color }} aria-hidden="true" />
          {words} · {total(activity, key)}
        </span>
      ))}
    </div>
  );
}

const CHART_W = 240;
const CHART_H = 80;
const hourWords = (at: number) => new Date(at).toLocaleTimeString([], { hour: "numeric" });

/** "3 PM to 4 PM". */
export const spanWords = (hour: string) =>
  `${hourWords(Date.parse(hour))} to ${hourWords(Date.parse(hour) + 3_600_000)}`;

/** One hour's bar, dimmed while another hour is picked. */
function Bar({
  hour,
  x,
  width,
  top,
  dim,
}: {
  hour: QueueHour;
  x: number;
  width: number;
  top: number;
  dim: boolean;
}) {
  const y = (value: number) => (value / top) * (CHART_H - 2);
  const base = CHART_H - 1;
  const [finished, failed] = [y(hour.finished), y(hour.failed)];
  return (
    <g opacity={dim ? 0.35 : 1}>
      <rect className="finished" x={x} y={base - finished} width={width} height={finished} rx={1} />
      <rect
        className="failed"
        x={x}
        y={base - finished - failed}
        width={width}
        height={failed}
        rx={1}
      />
    </g>
  );
}

/**
 * Finished and failed tries per hour over the last 24 hours. Press or drag along it to pick an
 * hour (a range input lies over the bars, so the keyboard works too); the row under it says what
 * happened then and opens those jobs.
 */
export function ActivityChart({ activity }: { activity: QueueHour[] }) {
  const [picked, setPicked] = useState<number | null>(null);
  if (activity.length === 0) return null;
  const top = Math.max(1, ...activity.map((h) => h.finished + h.failed));
  const step = CHART_W / activity.length;
  const hour = picked === null ? undefined : activity[picked];
  const words = hour ? `${hour.finished} passed, ${hour.failed} failed` : "";
  return (
    <div className="card stack">
      <ActivityLegend activity={activity} />
      <div className="activity-pick">
        <svg
          className="activity-chart"
          viewBox={`0 0 ${CHART_W} ${CHART_H}`}
          preserveAspectRatio="none"
          aria-hidden="true"
        >
          {activity.map((h, index) => (
            <Bar
              key={h.hour}
              hour={h}
              x={index * step}
              width={Math.max(step - 2, 1)}
              top={top}
              dim={picked !== null && picked !== index}
            />
          ))}
          <line className="base" x1={0} x2={CHART_W} y1={CHART_H - 0.5} y2={CHART_H - 0.5} />
        </svg>
        <input
          type="range"
          min={0}
          max={activity.length - 1}
          value={picked ?? activity.length - 1}
          aria-label="Hour"
          aria-valuetext={hour ? `${spanWords(hour.hour)}: ${words}` : "No hour picked"}
          onChange={(event) => setPicked(Number(event.target.value))}
          onClick={(event) => setPicked(Number(event.currentTarget.value))}
        />
      </div>
      <div className="activity-axis muted small" aria-hidden="true">
        {activity
          .filter((_, index) => index % 6 === 0)
          .map((h) => (
            <span key={h.hour}>{hourWords(Date.parse(h.hour))}</span>
          ))}
      </div>
      <Link
        className="activity-row"
        to={hour ? `/agents?show=day&hour=${encodeURIComponent(hour.hour)}` : "/agents?show=day"}
      >
        <span className="grow">
          {hour ? spanWords(hour.hour) : "All 24 hours"}
          {hour && <span className="muted small"> · {words}</span>}
        </span>
        <ChevronRight size={16} className="muted" aria-hidden="true" />
      </Link>
    </div>
  );
}
