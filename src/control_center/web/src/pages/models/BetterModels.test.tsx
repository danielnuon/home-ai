/** @file Tests for Better models: what a run found, what it refused, and runs that say nothing. */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { FinderRow, ModelFinder } from "../../api/types";
import { fakeServer, renderPage } from "../../test/render";
import { BetterModels } from "./BetterModels";

const row = (over: Partial<FinderRow>): FinderRow => ({
  family: "CODE",
  current: "Old",
  current_score: 0.64,
  current_tps: 64,
  found: "New",
  found_score: 0.7,
  found_tps: 58,
  better: true,
  ...over,
});

const run = (over: Partial<ModelFinder> = {}): ModelFinder => ({
  available: true,
  problem: "",
  started: "2026-01-02T10:00:00+00:00",
  finished: "2026-01-02T12:00:00+00:00",
  complete: true,
  tested: 4,
  rows: [row({})],
  refused: [{ name: "Huge", reasons: ["too large for this Mac"] }],
  ...over,
});

const LIVE = {
  live: true,
  areas: [
    { path: "/model-finder", name: "Better models", status: "not_built", phase: "", note: "" },
  ],
};

function show(answer: ModelFinder, build: unknown = { live: false, areas: [] }) {
  const sent = fakeServer({
    "GET /api/v1/model-finder": () => answer,
    "GET /api/v1/build": () => build,
  });
  renderPage(<BetterModels />);
  return sent;
}

describe("Better models", () => {
  it("shows a better model and opens the comparison", async () => {
    show(run());
    await userEvent.click(await screen.findByRole("button", { name: /Coding.*\+6 points/ }));
    const sheet = await screen.findByRole("dialog", { name: "Coding" });
    expect(within(sheet).getByText("70%")).toHaveClass("status-healthy");
    expect(within(sheet).getByText("58 tok/s")).not.toHaveClass("status-healthy");
  });

  it("keeps the current model, or says it wasn't compared", async () => {
    show(
      run({
        rows: [
          row({ family: "REVIEW", found: "Old", better: false }),
          row({ family: "EMBED", found: "", found_score: null, found_tps: null, better: false }),
        ],
      }),
    );
    expect(
      await screen.findByRole("button", { name: /Reviewing.*Keep current/ }),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Search.*Not compared/ })).toBeInTheDocument();
  });

  it("never claims a gain of zero points", async () => {
    show(run({ rows: [row({ current_score: 0.701, found_score: 0.704 })] }));
    expect(await screen.findByText("Slightly better")).toBeInTheDocument();
  });

  it("lists what was refused and why", async () => {
    show(run());
    await userEvent.click(await screen.findByRole("button", { name: "1 refused" }));
    expect(await screen.findByText("too large for this Mac")).toBeInTheDocument();
  });

  it("says a run stopped early, and why there is no run", async () => {
    show(run({ complete: false }));
    expect(await screen.findByText(/stopped early/)).toBeInTheDocument();
  });

  it("says why there is nothing to show", async () => {
    show(run({ available: false, problem: "No test run yet." }));
    expect(await screen.findByText("No test run yet.")).toBeInTheDocument();
  });

  it("stays away until its server half works on this Brain", async () => {
    const sent = show(run(), LIVE);
    await waitFor(() => expect(sent.some(({ path }) => path === "/api/v1/build")).toBe(true));
    await new Promise((done) => setTimeout(done, 50));
    expect(screen.queryByText("Better models")).toBeNull();
    expect(sent.some(({ path }) => path.endsWith("model-finder"))).toBe(false);
  });
});
