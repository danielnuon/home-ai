/**
 * @file BuildQueue widget: queue workload summary with valid and invalid data.
 */
import { screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { useLocalQueue } from "../../api/queries";
import type { LocalQueueOverview } from "../../api/types";
import { fakeServer, renderPage } from "../../test/render";
import BuildQueue from "./BuildQueue";

const BASE: LocalQueueOverview = {
  available: true,
  problem: null,
  updated: new Date().toISOString(),
  stale: false,
  counts: { done: 908, review: 170, running: 4, pending: 105, blocked: 20 },
  tasks: [],
  finished_total: 0,
  events: [],
  workers: 0,
  activity: [],
  reviews: [],
};

afterEach(() => {
  vi.restoreAllMocks();
});

test("renders Queue workload with open, done counts and full detail", async () => {
  fakeServer({ "GET /api/v1/local-queue": () => BASE });
  renderPage(<BuildQueue />);

  await waitFor(() =>
    expect(screen.getByText("Queue · 299 open · 908 done")).toBeInTheDocument(),
  );
  expect(screen.getByText("Reported on")).toBeInTheDocument();
  expect(
    screen.getByText(/170 in review · 4 running · 105 pending · 20 blocked/),
  ).toBeInTheDocument();
});

test("compact preserves totals and time but omits details", async () => {
  fakeServer({ "GET /api/v1/local-queue": () => BASE });
  renderPage(<BuildQueue compact />);

  await waitFor(() =>
    expect(screen.getByText("Queue · 299 open · 908 done")).toBeInTheDocument(),
  );
  expect(screen.getByText("Reported on")).toBeInTheDocument();
  expect(screen.queryByText(/170 in review/)).not.toBeInTheDocument();
});

test("zero values still render Queue workload element", async () => {
  const zero: LocalQueueOverview = {
    ...BASE,
    counts: { done: 0, review: 0, running: 0, pending: 0, blocked: 0 },
  };
  fakeServer({ "GET /api/v1/local-queue": () => zero });
  renderPage(<BuildQueue />);

  await waitFor(() =>
    expect(screen.getByText("Queue · 0 open · 0 done")).toBeInTheDocument(),
  );
  expect(screen.getByText("Reported on")).toBeInTheDocument();
});

test("stale data produces no Queue workload element", async () => {
  const stale: LocalQueueOverview = { ...BASE, stale: true };
  vi.mock("../../api/queries", () => ({
    useLocalQueue: () => ({
      data: stale,
      isLoading: false,
      isError: false,
      isFetching: false,
      refetch: vi.fn(),
      error: null,
    }),
  }));
  renderPage(<BuildQueue />);

  await waitFor(() =>
    expect(screen.queryByRole("status", { name: /Queue workload/ })).not.toBeInTheDocument(),
  );
});

test("unavailable data produces no Queue workload element", async () => {
  const unavailable: LocalQueueOverview = { ...BASE, available: false };
  vi.mock("../../api/queries", () => ({
    useLocalQueue: () => ({
      data: unavailable,
      isLoading: false,
      isError: false,
      isFetching: false,
      refetch: vi.fn(),
      error: null,
    }),
  }));
  renderPage(<BuildQueue />);

  await waitFor(() =>
    expect(screen.queryByRole("status", { name: /Queue workload/ })).not.toBeInTheDocument(),
  );
});

test("problem data produces no Queue workload element", async () => {
  const problem: LocalQueueOverview = { ...BASE, problem: "disk full" };
  vi.mock("../../api/queries", () => ({
    useLocalQueue: () => ({
      data: problem,
      isLoading: false,
      isError: false,
      isFetching: false,
      refetch: vi.fn(),
      error: null,
    }),
  }));
  renderPage(<BuildQueue />);

  await waitFor(() =>
    expect(screen.queryByRole("status", { name: /Queue workload/ })).not.toBeInTheDocument(),
  );
});

test("null build_counts produces no Queue workload element", async () => {
  const nullCounts: LocalQueueOverview = { ...BASE, counts: null as unknown as LocalQueueOverview["counts"] };
  vi.mock("../../api/queries", () => ({
    useLocalQueue: () => ({
      data: nullCounts,
      isLoading: false,
      isError: false,
      isFetching: false,
      refetch: vi.fn(),
      error: null,
    }),
  }));
  renderPage(<BuildQueue />);

  await waitFor(() =>
    expect(screen.queryByRole("status", { name: /Queue workload/ })).not.toBeInTheDocument(),
  );
});

test("missing count key produces no Queue workload element", async () => {
  const missing: LocalQueueOverview = {
    ...BASE,
    counts: { done: 1, review: 2, running: 3, pending: 4 } as unknown as LocalQueueOverview["counts"],
  };
  vi.mock("../../api/queries", () => ({
    useLocalQueue: () => ({
      data: missing,
      isLoading: false,
      isError: false,
      isFetching: false,
      refetch: vi.fn(),
      error: null,
    }),
  }));
  renderPage(<BuildQueue />);

  await waitFor(() =>
    expect(screen.queryByRole("status", { name: /Queue workload/ })).not.toBeInTheDocument(),
  );
});

test("negative count produces no Queue workload element", async () => {
  const negative: LocalQueueOverview = {
    ...BASE,
    counts: { done: -1, review: 2, running: 3, pending: 4, blocked: 5 },
  };
  vi.mock("../../api/queries", () => ({
    useLocalQueue: () => ({
      data: negative,
      isLoading: false,
      isError: false,
      isFetching: false,
      refetch: vi.fn(),
      error: null,
    }),
  }));
  renderPage(<BuildQueue />);

  await waitFor(() =>
    expect(screen.queryByRole("status", { name: /Queue workload/ })).not.toBeInTheDocument(),
  );
});

test("string count produces no Queue workload element", async () => {
  const str: LocalQueueOverview = {
    ...BASE,
    counts: { done: "bad" as unknown as number, review: 2, running: 3, pending: 4, blocked: 5 },
  };
  vi.mock("../../api/queries", () => ({
    useLocalQueue: () => ({
      data: str,
      isLoading: false,
      isError: false,
      isFetching: false,
      refetch: vi.fn(),
      error: null,
    }),
  }));
  renderPage(<BuildQueue />);

  await waitFor(() =>
    expect(screen.queryByRole("status", { name: /Queue workload/ })).not.toBeInTheDocument(),
  );
});

test("decimal count produces no Queue workload element", async () => {
  const decimal: LocalQueueOverview = {
    ...BASE,
    counts: { done: 1.5, review: 2, running: 3, pending: 4, blocked: 5 },
  };
  vi.mock("../../api/queries", () => ({
    useLocalQueue: () => ({
      data: decimal,
      isLoading: false,
      isError: false,
      isFetching: false,
      refetch: vi.fn(),
      error: null,
    }),
  }));
  renderPage(<BuildQueue />);

  await waitFor(() =>
    expect(screen.queryByRole("status", { name: /Queue workload/ })).not.toBeInTheDocument(),
  );
});

test("bool count produces no Queue workload element", async () => {
  const boolCount: LocalQueueOverview = {
    ...BASE,
    counts: { done: true as unknown as number, review: 2, running: 3, pending: 4, blocked: 5 },
  };
  vi.mock("../../api/queries", () => ({
    useLocalQueue: () => ({
      data: boolCount,
      isLoading: false,
      isError: false,
      isFetching: false,
      refetch: vi.fn(),
      error: null,
    }),
  }));
  renderPage(<BuildQueue />);

  await waitFor(() =>
    expect(screen.queryByRole("status", { name: /Queue workload/ })).not.toBeInTheDocument(),
  );
});

test("invalid time produces no Queue workload element", async () => {
  const invalidTime: LocalQueueOverview = { ...BASE, updated: null };
  vi.mock("../../api/queries", () => ({
    useLocalQueue: () => ({
      data: invalidTime,
      isLoading: false,
      isError: false,
      isFetching: false,
      refetch: vi.fn(),
      error: null,
    }),
  }));
  renderPage(<BuildQueue />);

  await waitFor(() =>
    expect(screen.queryByRole("status", { name: /Queue workload/ })).not.toBeInTheDocument(),
  );
});
