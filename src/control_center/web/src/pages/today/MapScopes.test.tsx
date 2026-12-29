/**
 * @file MapScopes: BuildMap scope toggle between full and first version.
 */
import { screen } from "@testing-library/react";
import { fireEvent } from "@testing-library/react";
import { expect, test, vi } from "vitest";

vi.mock("./milestones", () => ({
  milestoneCounts: (items: Milestone[]) => {
    const counts: Record<string, number> = {};
    for (const m of items) counts[m.state] = (counts[m.state] ?? 0) + 1;
    return counts;
  },
  milestoneGroups: (items: Milestone[]) => {
    const groups: Map<string, Milestone[]> = new Map();
    for (const m of items) {
      const g = groups.get(m.group) ?? [];
      g.push(m);
      groups.set(m.group, g);
    }
    return Array.from(groups.entries());
  },
  MILESTONE_LABELS: { done: "Done", waiting: "Waiting", blocked: "Blocked" },
  selectMilestones: (items: Milestone[], scope: string) =>
    scope === "first" ? items.filter((m) => m.scope !== "later") : items,
}));

import { renderPage } from "../../test/render";
import { BuildMap } from "./BuildMap";

const common = { group: "Core", detail: "Detail", evidence: "Evidence", activity: "" };

const roadmap = {
  reported: null,
  milestones: [
    { id: "m1", title: "First milestone", scope: "full", state: "done", ...common },
    { id: "m2", title: "Second milestone", scope: "full", state: "waiting", ...common },
  ],
} as const;

test("BuildMap First version switches scope and updates 50% to 100%", async () => {
  renderPage(<BuildMap roadmap={roadmap} />);
  expect(screen.getByText(/Plan only/)).toBeInTheDocument();
  expect(screen.getByText(/50%/)).toBeInTheDocument();
  fireEvent.click(screen.getByText("First version"));
  await screen.findByText("100%");
});
