/** @file Tests for MilestoneSummary progress ring component. */
import { expect, test } from "vitest";
import { screen } from "@testing-library/react";
import { renderPage } from "../../test/render";
import { MilestoneSummary } from "./MilestoneSummary";
import type { Milestone } from "./milestones";

test("MilestoneSummary shows progress and remaining count", () => {
  const base: Milestone = {
    scope: "first",
    state: "done",
    id: "a",
    group: "Core",
    title: "One",
    detail: "Useful detail",
    evidence: "Source",
    activity: "",
  };
  const items: readonly Milestone[] = [
    base,
    { ...base, id: "b", state: "verify" },
    { ...base, id: "c", state: "building" },
  ];
  renderPage(<MilestoneSummary items={items} />);
  expect(screen.getByRole("progressbar")).toBeTruthy();
  expect(screen.getByRole("progressbar")).toHaveAttribute("aria-label", "Milestones done");
  expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuemax", "3");
  expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "1");
  expect(screen.getByText("33%")).toBeTruthy();
  expect(screen.getByText("2 remaining")).toBeTruthy();
});
