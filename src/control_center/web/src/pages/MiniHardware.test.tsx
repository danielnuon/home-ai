/**
 * @file Mini hardware card: render, stale detection, timer cleanup.
 */
import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { MiniHardware } from "./MiniHardware";
import type { SystemOverview } from "../api/types";

vi.mock("./MiniMeter", () => ({
  MiniMeter: ({
    label,
    value,
    level,
    detail,
  }: {
    label: string;
    value: string;
    level: number | null;
    detail?: string;
  }) => (
    <div data-testid={`meter-${label}`} data-value={value} data-level={level ?? ""}>
      {label} {value}
      {detail ? ` ${detail}` : ""}
    </div>
  ),
}));

type HardwareSample = NonNullable<SystemOverview["hardware"]>;

const makeSample = (overrides: Partial<HardwareSample> = {}): HardwareSample => ({
  sampled_at: new Date().toISOString(),
  simulated: false,
  core_count: 10,
  cpu_percent: 32,
  gpu_percent: 18,
  memory_used_bytes: 6_442_450_432,
  memory_total_bytes: 17_179_869_184,
  swap_used_bytes: 268_435_456,
  disk_free_bytes: 53_687_091_200,
  disk_total_bytes: 1_000_000_000_000,
  pressure: "normal",
  thermal: "nominal",
  ...overrides,
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

beforeEach(() => {
  vi.useFakeTimers();
});

describe("MiniHardware", () => {
  it("renders the fresh state with CPU, GPU and memory meters", () => {
    const sample = makeSample();
    render(<MiniHardware sample={sample} />);
    expect(screen.getByText("Mac mini")).toBeInTheDocument();
    expect(screen.getByTestId("meter-CPU")).toHaveTextContent("32%");
    expect(screen.getByTestId("meter-GPU")).toHaveTextContent("18%");
    expect(screen.getByTestId("meter-Memory")).toHaveTextContent("of 16 GiB");
    expect(screen.getByTestId("meter-Memory")).toHaveTextContent("6 GiB");
    expect(
      screen.getByText("Estimate includes active, wired and compressed pages."),
    ).toBeInTheDocument();
  });

  it("shows 0% for an explicit zero GPU and not for a missing GPU", () => {
    const withZero = makeSample({ gpu_percent: 0 });
    const { rerender } = render(<MiniHardware sample={withZero} />);
    expect(screen.getByTestId("meter-GPU")).toHaveTextContent("0%");

    const missing = makeSample({ gpu_percent: null });
    rerender(<MiniHardware sample={missing} />);
    expect(screen.getByTestId("meter-GPU")).toHaveTextContent("\u2014");
  });

  it("shows a simulated label when the sample is simulated", () => {
    const sample = makeSample({ simulated: true });
    render(<MiniHardware sample={sample} />);
    expect(screen.getByText("Sample data")).toBeInTheDocument();
  });

  it("renders compact mode without the estimated memory detail", () => {
    const sample = makeSample();
    render(<MiniHardware sample={sample} compact />);
    const cpuMeter = screen.getByTestId("meter-CPU");
    expect(cpuMeter).toHaveTextContent("32%");
    const memMeter = screen.getByTestId("meter-Memory");
    expect(memMeter).not.toHaveTextContent("of 16 GiB");
  });

  it("renders full estimated memory with readable binary units", () => {
    const sample = makeSample({ memory_used_bytes: 6_442_450_432 });
    render(<MiniHardware sample={sample} />);
    const memMeter = screen.getByTestId("meter-Memory");
    expect(memMeter).toHaveTextContent("of 16 GiB");
  });

  it("transitions to stale after advancing clock 100s with no rerender", () => {
    const sample = makeSample();
    render(<MiniHardware sample={sample} />);
    expect(screen.queryByText("Readings are stale")).not.toBeInTheDocument();

    act(() => {
      vi.advanceTimersByTime(100_000);
    });

    expect(screen.getByText("Readings are stale")).toBeInTheDocument();
  });

  it("recovers to fresh after rerendering with a new sample", () => {
    const sample = makeSample();
    const { rerender } = render(<MiniHardware sample={sample} />);
    expect(screen.queryByText("Readings are stale")).not.toBeInTheDocument();

    act(() => {
      vi.advanceTimersByTime(100_000);
    });

    expect(screen.getByText("Readings are stale")).toBeInTheDocument();

    const freshSample = makeSample({ sampled_at: new Date().toISOString() });
    rerender(<MiniHardware sample={freshSample} />);
    expect(screen.queryByText("Readings are stale")).not.toBeInTheDocument();
  });

  it("shows unavailable for null data", () => {
    render(<MiniHardware sample={null} />);
    expect(screen.getByText("Hardware readings unavailable")).toBeInTheDocument();
  });

  it("shows unavailable for invalid sampled_at", () => {
    const sample = makeSample({ sampled_at: "not-a-date" });
    render(<MiniHardware sample={sample} />);
    expect(screen.getByText("Hardware readings unavailable")).toBeInTheDocument();
  });

  it("cleans up timer on unmount", () => {
    const sample = makeSample();
    const { unmount } = render(<MiniHardware sample={sample} />);
    const clearIntervalSpy = vi.spyOn(globalThis, "clearInterval");
    unmount();
    expect(clearIntervalSpy).toHaveBeenCalled();
  });
});
