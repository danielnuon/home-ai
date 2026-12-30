/**
 * @file Proves the current plan refetches when queue status changes.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { useBuildProgress } from "./queries";
import { useLiveEvents } from "./events";
import { fakeServer } from "../test/render";

/** Stands in for the browser's EventSource and lets the test deliver events by hand. */
class FakeEventSource {
  static latest: FakeEventSource;
  private readonly listeners = new Map<string, (event: MessageEvent<string>) => void>();

  constructor() {
    FakeEventSource.latest = this;
  }

  addEventListener(kind: string, listener: (event: MessageEvent<string>) => void): void {
    this.listeners.set(kind, listener);
  }

  close(): void {
    this.listeners.clear();
  }

  deliver(kind: string, id: number, payload: unknown): void {
    this.listeners.get(kind)?.(
      new MessageEvent(kind, {
        data: JSON.stringify(payload),
        lastEventId: String(id),
      }),
    );
  }
}

function Subscriber() {
  const query = useBuildProgress();
  useLiveEvents();
  return <div data-testid="updated">{String(query.data?.updated ?? "")}</div>;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

test("useBuildProgress refetches when queue status changes", async () => {
  vi.stubGlobal("EventSource", FakeEventSource);
  let count = 0;
  const sent = fakeServer({
    "GET /api/v1/build-progress": () => ({
      updated: ++count === 1 ? "2026-12-26" : "2026-12-27",
    }),
  });
  const client = new QueryClient({
    defaultOptions: {
      queries: { staleTime: Infinity, retry: false },
    },
  });
  render(
    <QueryClientProvider client={client}>
      <Subscriber />
    </QueryClientProvider>,
  );

  expect(await screen.findByText("2026-12-26")).toBeInTheDocument();

  await act(async () => {
    FakeEventSource.latest.deliver("hello", 1, {
      now: "2026-10-30T09:00:00+00:00",
      boot: "first-run",
      events_version: 1,
    });
    FakeEventSource.latest.deliver("changed", 2, { resources: ["local-queue"] });
  });

  expect(await screen.findByText("2026-12-27")).toBeInTheDocument();
  expect(sent.filter((r) => r.path === "/api/v1/build-progress")).toHaveLength(2);
});
