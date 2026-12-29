/** @file Milestone helpers for the today page: selection, counts, grouping, and labels. */

import type { BuildProgress } from "../../api/types";

/** A single milestone entry from the build roadmap. */
export type Milestone = NonNullable<BuildProgress["roadmap"]>["milestones"][number];

/** Filter scope: "first" or "full" build milestones. */
export type BuildScope = "first" | "full";

/**
 * Return milestones filtered by scope, preserving original order.
 * "first" keeps only scope-first rows; "full" keeps first and full.
 */
export function selectMilestones(items: readonly Milestone[], scope: BuildScope): Milestone[] {
  const allowed = scope === "first" ? ["first"] : ["first", "full"];
  return items.filter((m) => allowed.includes(m.scope));
}

/**
 * Count milestones by state and compute summary stats.
 * left = total - done; percent = floor(100 * done / total) or 0.
 */
export function milestoneCounts(items: readonly Milestone[]): {
  total: number;
  done: number;
  building: number;
  verify: number;
  waiting: number;
  unplanned: number;
  left: number;
  percent: number;
} {
  const total = items.length;
  let done = 0;
  let building = 0;
  let verify = 0;
  let waiting = 0;
  let unplanned = 0;

  for (const m of items) {
    switch (m.state) {
      case "done":
        done += 1;
        break;
      case "building":
        building += 1;
        break;
      case "verify":
        verify += 1;
        break;
      case "waiting":
        waiting += 1;
        break;
      case "unplanned":
        unplanned += 1;
        break;
    }
  }

  const left = total - done;
  const percent = total === 0 ? 0 : Math.floor((100 * done) / total);

  return { total, done, building, verify, waiting, unplanned, left, percent };
}

/**
 * Group milestones by their group key, preserving first-occurrence order
 * of groups and item order within each group.
 */
export function milestoneGroups(items: readonly Milestone[]): [string, Milestone[]][] {
  const groupMap = new Map<string, Milestone[]>();

  for (const item of items) {
    const group = item.group;
    const existing = groupMap.get(group);
    if (existing) {
      existing.push(item);
    } else {
      groupMap.set(group, [item]);
    }
  }

  const result: [string, Milestone[]][] = [];
  for (const [key, values] of groupMap) {
    result.push([key, values]);
  }

  return result;
}

/** Labels mapping each milestone state to its display string. */
export const MILESTONE_LABELS: Record<Milestone["state"], string> = {
  done: "Done",
  building: "In progress",
  verify: "Needs verification",
  waiting: "Waiting",
  unplanned: "To plan",
};
