/** @file Tests that hiding completed rows still counts all work. */
import { fireEvent, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { renderPage } from "../../test/render";
import { MilestoneGroup } from "./MilestoneGroup";

test("hiding completed rows still counts all work", async () => {
  const items = [
    {
      id: "old",
      title: "Old",
      group: "Tools",
      scope: "full",
      state: "done",
      detail: "completed",
      evidence: "Queue",
      activity: "",
    },
    {
      id: "new",
      title: "New",
      group: "Tools",
      scope: "full",
      state: "building",
      detail: "in progress",
      evidence: "Queue",
      activity: "1 in review",
    },
  ] as const;

  renderPage(<MilestoneGroup title="Tools" remaining={true} items={items} />);

  expect(screen.getByText("1/2")).toBeTruthy();

  fireEvent.click(screen.getByRole("button", { name: /Tools/ }));

  await screen.findByText("1 in review");
  expect(screen.getByText("New")).toBeTruthy();
  expect(screen.queryByText("Old")).toBeNull();
  expect(screen.getByText("1/2")).toBeTruthy();
});
