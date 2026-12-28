/**
 * @file Proves the current plan refetches when queue status changes.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { useBuildProgress } from "./queries";
import { useLiveEvents } from "./events";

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

test("useBuildProgress refetches when queue status changes", async () => {
  vi.stubGlobal("EventSource", FakeEventSource);
  const sendRequest = vi.fn();
  const sent = vi.fn();
  const fakeServer = vi.fn(() => ({
    "GET /api/v1/build-progress": () => {
      const count = sendRequest();
      return {
        updated: count === 0 ? "2026-12-26" : "2026-12-27",
        focus: "build",
        next: [],
        phases: [],
      };
    },
  }));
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

  expect(await screen.findByTestId("updated")).toHaveTextContent("2026-12-26");

  await act(async () => {
    FakeEventSource.latest.deliver("hello", 1, {
      now: "2026-10-30T09:00:00+00:00",
      boot: "first-run",
      events_version: 1,
    });
    FakeEventSource.latest.deliver("changed", 2, { resources: ["local-queue"] });
    FakeEventSource.latest.deliver("hello", 3, {
      now: "2026-10-30T09:00:00+00:00",
      boot: "second-run",
      events_version: 1,
    });
  });

  expect(await screen.findByTestId("updated")).toHaveTextContent("2026-12-27");
  expect(sendRequest).toHaveBeenCalledTimes(2);
  vi.unstubAllGlobals();
});
