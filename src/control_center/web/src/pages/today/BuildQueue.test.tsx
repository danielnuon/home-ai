/**
 * @file BuildQueue widget: queue workload summary with valid and invalid data.
 */
import { screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { useLocalQueue } from "../../api/queries";
import { fakeServer, renderPage } from "../../test/render";
import { BuildQueue } from "./BuildQueue";

const BASE = {
  available: true,
  problem: null,
  updated: new Date().toISOString(),
  stale: false,
  counts: { done: 1 },
  tasks: ["DO-NOT-DISPLAY"],
  finished_total: 17,
  events: [],
  workers: 0,
  activity: [],
  reviews: [],
  build_counts: { done: 908, review: 170, running: 4, pending: 105, blocked: 20 },
};

function Probe() {
  return <span>{useLocalQueue().status}</span>;
}

function renderWithProbe(compact = false) {
  renderPage(
    <>
      <BuildQueue compact={compact} />
      <Probe />
    </>,
  );
}

test.each([
  { name: "stale", patch: { stale: true } },
  { name: "unavailable", patch: { available: false } },
  { name: "problem", patch: { problem: "disk full" } },
  { name: "null build_counts", patch: { build_counts: null } },
  { name: "missing build_counts", patch: { build_counts: undefined } },
  { name: "null time", patch: { updated: null } },
  { name: "malformed time", patch: { updated: "not a date" } },
  { name: "negative count", patch: { build_counts: { ...BASE.build_counts, done: -1 } } },
  {
    name: "unsafe count",
    patch: { build_counts: { ...BASE.build_counts, done: Number.MAX_SAFE_INTEGER + 1 } },
  },
  { name: "string count", patch: { build_counts: { ...BASE.build_counts, done: "bad" } } },
  { name: "bool count", patch: { build_counts: { ...BASE.build_counts, done: true } } },
  { name: "decimal count", patch: { build_counts: { ...BASE.build_counts, done: 1.5 } } },
  { name: "missing key", patch: { build_counts: { ...BASE.build_counts, done: undefined } } },
  {
    name: "overflow sum",
    patch: { build_counts: { ...BASE.build_counts, done: Number.MAX_SAFE_INTEGER } },
  },
])("invalid $name produces no Queue workload", async ({ patch }) => {
  const response = { ...BASE, ...patch };
  fakeServer({ "GET /api/v1/local-queue": () => response });
  renderWithProbe();
  await screen.findByText("success");
  expect(screen.queryByRole("group", { name: "Queue workload" })).not.toBeInTheDocument();
});

test("renders Queue workload with open, done counts and full detail", async () => {
  fakeServer({ "GET /api/v1/local-queue": () => BASE });
  renderWithProbe();
  await screen.findByText("success");
  expect(screen.getByRole("group", { name: "Queue workload" })).toBeInTheDocument();
  expect(screen.queryByText("DO-NOT-DISPLAY")).not.toBeInTheDocument();
  expect(screen.getByText("Queue · 299 open · 908 done")).toBeInTheDocument();
  expect(screen.getByText(/Reported /)).toBeInTheDocument();
  expect(
    screen.getByText(/170 in review · 4 running · 105 pending · 20 blocked/),
  ).toBeInTheDocument();
});

test("compact preserves totals and time but omits details", async () => {
  fakeServer({ "GET /api/v1/local-queue": () => BASE });
  renderWithProbe(true);
  await screen.findByText("success");
  expect(screen.getByRole("group", { name: "Queue workload" })).toBeInTheDocument();
  expect(screen.queryByText("DO-NOT-DISPLAY")).not.toBeInTheDocument();
  expect(screen.getByText("Queue · 299 open · 908 done")).toBeInTheDocument();
  expect(screen.getByText(/Reported /)).toBeInTheDocument();
  expect(screen.queryByText(/170 in review/)).not.toBeInTheDocument();
});

test("zero values still render Queue workload element", async () => {
  const zero = {
    ...BASE,
    build_counts: {
      done: 0,
      review: 0,
      running: 0,
      pending: 0,
      blocked: 0,
    },
  };
  fakeServer({ "GET /api/v1/local-queue": () => zero });
  renderWithProbe();
  await screen.findByText("success");
  expect(screen.getByRole("group", { name: "Queue workload" })).toBeInTheDocument();
  expect(screen.queryByText("DO-NOT-DISPLAY")).not.toBeInTheDocument();
  expect(screen.getByText("Queue · 0 open · 0 done")).toBeInTheDocument();
  expect(screen.getByText(/Reported /)).toBeInTheDocument();
});
