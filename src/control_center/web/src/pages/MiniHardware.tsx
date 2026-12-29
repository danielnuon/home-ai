/**
 * @file Mini hardware card showing CPU, GPU, memory and time.
 */

import { useEffect, useState } from "react";
import type { SystemOverview } from "../api/types";
import { clockTime } from "../design/time";
import {
  fraction,
  gib,
  percent,
  sampleState,
  swapText,
} from "./miniReadings";
import "./miniHardware.css";
import { MiniMeter } from "./MiniMeter";

/**
 * Display the unavailable state when there is no sample or invalid stamp.
 */
function Unavailable() {
  return (
    <div className="mini-hw-unavailable">Hardware readings unavailable</div>
  );
}

/**
 * Display the stale state when readings are older than 90 seconds.
 */
function Stale({ time }: { time: string }) {
  return (
    <div className="mini-hw-stale">
      Readings are stale
      <br />
      {time}
    </div>
  );
}

/**
 * Render the header row with Mac mini title, simulated marker and clock.
 */
function Header({
  simulated,
  stamp,
  state,
}: {
  simulated: boolean;
  stamp: string;
  state: "fresh" | "stale" | "missing";
}) {
  const time = clockTime(stamp);
  return (
    <div className="mini-hw-head">
      <strong>Mac mini</strong>
      <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
        {simulated && (
          <span className="mini-hw-simulated">Sample data</span>
        )}
        {state === "fresh" && (
          <span style={{ fontSize: 11, color: "#555" }}>
            Updated {time}
          </span>
        )}
      </div>
    </div>
  );
}

/**
 * Render the grid of three MiniMeters for CPU, GPU and Memory.
 */
function Grid({
  cpu,
  gpu,
  memUsed,
  memTotal,
  compact,
}: {
  cpu: number | null;
  gpu: number | null;
  memUsed: number | null;
  memTotal: number | null;
  compact: boolean;
}) {
  const cpuLevel = cpu !== null ? cpu : null;
  const gpuLevel = gpu !== null ? gpu : null;
  const memLevel = fraction(memUsed, memTotal);
  const memValue = percent(
    memLevel !== null ? Math.round(memLevel) : null
  );
  const memDetail =
    !compact && memTotal !== null
      ? "Estimated of " + gib(memTotal)
      : undefined;

  return (
    <div className="mini-hw-grid">
      <MiniMeter label="CPU" value={percent(cpu)} level={cpuLevel} />
      <MiniMeter label="GPU" value={percent(gpu)} level={gpuLevel} />
      <MiniMeter
        label="Memory"
        value={compact ? percent(
          memLevel !== null ? Math.round(memLevel) : null
        ) : gib(memUsed)}
        level={memLevel}
        detail={memDetail}
      />
    </div>
  );
}

/**
 * Render the details paragraph shown only in full mode.
 */
function Details({
  coreCount,
  pressure,
  swap,
  thermal,
  diskFree,
  memTotal,
  memUsed,
}: {
  coreCount: number | null;
  pressure: string | null;
  swap: number | null;
  thermal: string | null;
  diskFree: number | null;
  memTotal: number | null;
  memUsed: number | null;
}) {
  const memLevel = fraction(memUsed, memTotal);
  const memPct = memLevel !== null ? Math.round(memLevel) : null;

  return (
    <div className="mini-hw-details">
      <div>
        Cores: {coreCount ?? "\u2014"} | Pressure: {pressure ?? "\u2014"} | Swap:{" "}
        {swapText(swap)}
      </div>
      <div>
        Thermal: {thermal ?? "\u2014"} | Disk free: {gib(diskFree)}
      </div>
      {memPct !== null && (
        <div className="mini-hw-estimate">
          Memory includes active, wired and compressed pages.
        </div>
      )}
    </div>
  );
}

/**
 * Render the fresh state with all hardware readings.
 */
function Fresh({
  sample,
  compact,
}: {
  sample: NonNullable<SystemOverview["hardware"]>;
  compact: boolean;
}) {
  return (
    <>
      <Header
        simulated={sample.simulated}
        stamp={sample.sampled_at}
        state="fresh"
      />
      <Grid
        cpu={sample.cpu_percent}
        gpu={sample.gpu_percent}
        memUsed={sample.memory_used_bytes}
        memTotal={sample.memory_total_bytes}
        compact={compact}
      />
      {!compact && (
        <Details
          coreCount={sample.core_count}
          pressure={sample.pressure}
          swap={sample.swap_used_bytes}
          thermal={sample.thermal}
          diskFree={sample.disk_free_bytes}
          memTotal={sample.memory_total_bytes}
          memUsed={sample.memory_used_bytes}
        />
      )}
    </>
  );
}

/**
 * Mini hardware card showing CPU, GPU, estimated memory and the measured time.
 */
export function MiniHardware({
  sample,
  compact = false,
}: {
  sample: SystemOverview["hardware"];
  compact?: boolean;
}) {
  const [now, setNow] = useState(Date.now());

  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 5_000);
    return () => clearInterval(timer);
  }, []);

  if (!sample) {
    return (
      <div className="card mini-hw">
        <Header
          simulated={false}
          stamp=""
          state="missing"
        />
        <Unavailable />
      </div>
    );
  }

  const state = sampleState(sample.sampled_at, now);

  if (state === "missing") {
    return (
      <div className="card mini-hw">
        <Header
          simulated={false}
          stamp=""
          state="missing"
        />
        <Unavailable />
      </div>
    );
  }

  if (state === "stale") {
    return (
      <div className={`card ${compact ? "mini-hw-compact" : "mini-hw"}`}>
        <Header
          simulated={sample.simulated}
          stamp={sample.sampled_at}
          state="stale"
        />
        <Stale time={clockTime(sample.sampled_at)} />
      </div>
    );
  }

  return (
    <div className={`card ${compact ? "mini-hw-compact" : "mini-hw"}`}>
      <Fresh sample={sample} compact={compact} />
    </div>
  );
}
