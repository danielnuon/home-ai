/**
 * @file ScheduledNow: shows running scheduled jobs, hides when none or unreadable.
 */
import { screen, waitFor } from "@testing-library/react";
import { expect, test } from "vitest";
import { fakeServer, renderPage } from "../../test/render";
import { ScheduledNow } from "./ScheduledNow";

const SCHEDULE_OVERVIEW = {
  now: "2025-01-15T10:00:00Z",
  lock: { status: "healthy", label: "All clear" },
  quiet_hours: "22:00-06:00",
  jobs: [
    {
      id: "backup-daily",
      name: "Daily backup",
      when: "02:00",
      next_run: "2025-01-16T02:00:00Z",
      last_run: { status: "in_progress" as const, label: "Running" },
      heavy: true,
      paused: false,
    },
    {
      id: "daily-brief",
      name: "Daily brief",
      when: "08:00",
      next_run: "2025-01-16T08:00:00Z",
      last_run: { status: "healthy" as const, label: "All clear" },
      heavy: false,
      paused: false,
    },
  ],
};

test("scheduled work running now shows and opens Schedule", async () => {
  fakeServer({ "GET /api/v1/schedule": () => SCHEDULE_OVERVIEW });
  renderPage(<ScheduledNow />);
  expect(await screen.findByRole("heading", { name: "Scheduled work" })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /Daily backup/ })).toHaveAttribute("href", "/schedule");
  expect(screen.queryByRole("link", { name: /Daily brief/ })).not.toBeInTheDocument();
});

test("no scheduled work running shows nothing", async () => {
  const emptySchedule = {
    ...SCHEDULE_OVERVIEW,
    jobs: [
      {
        id: "daily-brief",
        name: "Daily brief",
        when: "08:00",
        next_run: "2025-01-16T08:00:00Z",
        last_run: { status: "healthy" as const, label: "All clear" },
        heavy: false,
        paused: false,
      },
    ],
  };
  const sent = fakeServer({ "GET /api/v1/schedule": () => emptySchedule });
  renderPage(<ScheduledNow />);
  await waitFor(() => expect(sent.some((r) => r.path === "/api/v1/schedule")).toBe(true));
  await waitFor(() => {
    expect(screen.queryByRole("heading", { name: "Scheduled work" })).not.toBeInTheDocument();
  });
});

test("a schedule that cannot be read shows nothing", async () => {
  const sent = fakeServer({});
  renderPage(<ScheduledNow />);
  await waitFor(() => expect(sent.some((r) => r.path === "/api/v1/schedule")).toBe(true));
  await waitFor(() => {
    expect(screen.queryByRole("heading", { name: "Scheduled work" })).not.toBeInTheDocument();
  });
});
