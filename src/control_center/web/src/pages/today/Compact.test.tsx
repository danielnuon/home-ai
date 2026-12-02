/**
 * @file Today on a phone: Needs you counts its items by type and opens a type to its cards.
 */
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import type { TodayOverview } from "../../api/types";
import { makeApproval, makeThread } from "../../test/factories";
import { fakeServer, renderPage } from "../../test/render";
import { CompactNeeds, groupNeeds, kindOf } from "./Compact";

const MESSAGE = makeApproval({ id: "AP-1", title: "Reply to Dr. Patel" });
const RENT = makeApproval({
  id: "AP-2",
  title: "Send rent reminders",
  recipient: null,
  draft: null,
  batch: [],
});
const RELEASE = makeApproval({
  id: "AP-3",
  title: "Release Lease Reminders 1.2",
  recipient: null,
  draft: null,
  release: {
    added_lines: 1,
    removed_lines: 0,
    files: 1,
    checks_passed: 1,
    checks_total: 1,
    rollback: "one step",
  } as NonNullable<TodayOverview["needs_you"][number]["release"]>,
});
const QUESTION = makeThread({ id: "TH-1", title: "Passport renewal" });

test("each pending item has one type, and empty types are left out", () => {
  expect(kindOf(MESSAGE)).toBe("messages");
  expect(kindOf(RELEASE)).toBe("releases");
  expect(kindOf(makeApproval({ approval_class: "C" }))).toBe("critical");
  const groups = groupNeeds([MESSAGE, RELEASE], [QUESTION]);
  expect(groups.map((g) => g.kind)).toEqual(["messages", "releases", "questions"]);
});

test("Needs you counts by type and opens a type to its cards", async () => {
  fakeServer({ "GET /api/v1/approvals": () => [MESSAGE, RENT, RELEASE] });
  const today = {
    needs_you: [MESSAGE],
    needs_you_threads: [QUESTION],
    needs_you_count: 4,
  } as unknown as TodayOverview;
  renderPage(<CompactNeeds today={today} />, "/");

  const messages = await screen.findByRole("button", { name: /Messages to send/ });
  await waitFor(() => expect(screen.getByText("4 waiting")).toBeInTheDocument());
  expect(screen.getByRole("button", { name: /Releases\s*1/ })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: /Questions from threads\s*1/ })).toBeInTheDocument();
  expect(screen.queryByText("Release Lease Reminders 1.2")).not.toBeInTheDocument();

  await userEvent.click(screen.getByRole("button", { name: /Releases/ }));
  expect(await screen.findByText("Release Lease Reminders 1.2")).toBeInTheDocument();
  expect(messages).toHaveAttribute("aria-expanded", "false");
});
