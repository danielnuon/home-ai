/**
 * @file Today's Live widget (decision 126) on real jobs: it opens Jobs, each row opens its job, and
 * it says why when there is nothing to show.
 */
import { screen, waitFor } from "@testing-library/react";
import { expect, test } from "vitest";
import { localQueue, localQueueRun } from "../../preview/queue";
import { fakeServer, renderPage } from "../../test/render";
import { LiveWidget } from "./LiveWidget";

const RUNS = {
  "GET /api/v1/local-queue/runs/garden-1/1": () => localQueueRun("garden-1", 1),
  "GET /api/v1/local-queue/runs/garden-2/1": () => localQueueRun("garden-2", 1),
  "GET /api/v1/local-queue/runs/garden-3/1": () => localQueueRun("garden-3", 1),
  "GET /api/v1/local-queue/runs/garden-4/1": () => localQueueRun("garden-4", 1),
};

test("the widget shows who is doing what, and every row opens its job", async () => {
  const sent = fakeServer({ "GET /api/v1/local-queue": localQueue, ...RUNS });
  renderPage(<LiveWidget />);
  expect(await screen.findByRole("link", { name: /Live.*4 working · 3 waiting/ })).toHaveAttribute(
    "href",
    "/agents",
  );
  expect(screen.getByRole("link", { name: /Bedrock · Garden app/ })).toHaveAttribute(
    "href",
    "/agents?job=garden-1",
  );
  expect(screen.getByRole("link", { name: /Mantle · Garden app: sort/ })).toHaveAttribute(
    "href",
    "/agents?job=garden-2",
  );
  expect(screen.getByRole("link", { name: /Basalt · Garden app: show/ })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /Magma · Garden app: print/ })).toBeInTheDocument();
  await waitFor(() => expect(screen.getAllByText("38 tok/s")).toHaveLength(4));
  expect(screen.getAllByText(/The date was never saved/)).toHaveLength(4);
  expect(sent.every((request) => request.method === "GET")).toBe(true);
});

test("with nothing running it says how many wait", async () => {
  const quiet = localQueue();
  quiet.tasks = quiet.tasks.filter((task) => task.state !== "running");
  fakeServer({ "GET /api/v1/local-queue": () => quiet });
  renderPage(<LiveWidget />);
  expect(await screen.findByText(/Nothing is running\. 3 waiting to start\./)).toBeInTheDocument();
});

test("a private job shows no title, and its run is never requested", async () => {
  const queue = localQueue();
  queue.tasks = queue.tasks
    .filter((task) => task.state === "running")
    .map((task) => ({ ...task, data_class: "restricted" as const }));
  const sent = fakeServer({ "GET /api/v1/local-queue": () => queue, ...RUNS });
  renderPage(<LiveWidget />);
  expect((await screen.findAllByText(/Private job/)).length).toBeGreaterThan(0);
  expect(screen.queryByText(/Garden app/)).toBeNull();
  expect(sent.some((request) => request.path.includes("/runs/"))).toBe(false);
});

test("without a report it says why, and an old report is flagged", async () => {
  fakeServer({
    "GET /api/v1/local-queue": () => ({
      ...localQueue(),
      available: false,
      problem: "No report yet.",
      tasks: [],
      counts: {},
    }),
  });
  const { unmount } = renderPage(<LiveWidget />);
  expect(await screen.findByText("No report yet.")).toBeInTheDocument();
  unmount();
  fakeServer({ "GET /api/v1/local-queue": () => ({ ...localQueue(), stale: true }), ...RUNS });
  renderPage(<LiveWidget />);
  expect(await screen.findByText(/No news from the agents since/)).toBeInTheDocument();
});
