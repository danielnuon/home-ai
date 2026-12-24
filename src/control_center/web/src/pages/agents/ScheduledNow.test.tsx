/**
 * @file ScheduledNow: shows running scheduled jobs, hides when none or unreadable.
 */
import { screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { useSchedule } from "../../api/queries";
import { fakeServer, renderPage } from "../../test/render";
import { ScheduledNow } from "./ScheduledNow";

/** Says when the schedule the section shares has been answered, so "nothing" isn't "not yet". */
function Answer() {
  const { isError, isSuccess } = useSchedule();
  return <p>{isSuccess ? "answered" : isError ? "refused" : "asking"}</p>;
}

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
  fakeServer({ "GET /api/v1/schedule": () => emptySchedule });
  renderPage(
    <>
      <ScheduledNow />
      <Answer />
    </>,
  );
  expect(await screen.findByText("answered")).toBeInTheDocument();
  expect(screen.queryByRole("heading", { name: "Scheduled work" })).not.toBeInTheDocument();
});

test("a schedule that cannot be read shows nothing", async () => {
  fakeServer({});
  renderPage(
    <>
      <ScheduledNow />
      <Answer />
    </>,
  );
  expect(await screen.findByText("refused")).toBeInTheDocument();
  expect(screen.queryByRole("heading", { name: "Scheduled work" })).not.toBeInTheDocument();
});
