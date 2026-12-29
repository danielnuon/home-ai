/**
 * @file Tests for milestone selection, counting, and grouping helpers.
 */
import { expect, test } from "vitest";
import type { Milestone } from "./milestones";
import { MILESTONE_LABELS, milestoneCounts, milestoneGroups, selectMilestones } from "./milestones";

/** Build a minimal Milestone fixture with unique string fields. */
function makeMilestone(override: Partial<Milestone> = {}): Milestone {
  return {
    scope: "first",
    state: "waiting",
    group: "default",
    id: "m-default",
    title: "Default Milestone",
    detail: "Default detail",
    evidence: "",
    activity: "",
    ...override,
  };
}

test("selectMilestones: first scope keeps only first rows", () => {
  const items = [
    makeMilestone({ scope: "first", id: "f1" }),
    makeMilestone({ scope: "full", id: "f2" }),
    makeMilestone({ scope: "first", id: "f3" }),
  ];
  const result = selectMilestones(items, "first");
  expect(result).toHaveLength(2);
  expect(result[0].id).toBe("f1");
  expect(result[1].id).toBe("f3");
});

test("selectMilestones: full scope keeps first and full rows", () => {
  const items = [
    makeMilestone({ scope: "first", id: "f1" }),
    makeMilestone({ scope: "full", id: "f2" }),
    makeMilestone({ scope: "first", id: "f3" }),
  ];
  const result = selectMilestones(items, "full");
  expect(result).toHaveLength(3);
});

test("selectMilestones: later scope is excluded", () => {
  const items = [
    makeMilestone({ scope: "first", id: "f1" }),
    makeMilestone({ scope: "later", id: "f2" }),
    makeMilestone({ scope: "full", id: "f3" }),
  ];
  const result = selectMilestones(items, "full");
  expect(result).toHaveLength(2);
  expect(result[0].id).toBe("f1");
  expect(result[1].id).toBe("f3");
});

test("milestoneCounts: all five states", () => {
  const items: Milestone[] = [
    makeMilestone({ state: "done", id: "s1" }),
    makeMilestone({ state: "building", id: "s2" }),
    makeMilestone({ state: "verify", id: "s3" }),
    makeMilestone({ state: "waiting", id: "s4" }),
    makeMilestone({ state: "unplanned", id: "s5" }),
  ];
  const counts = milestoneCounts(items);
  expect(counts).toEqual({
    total: 5,
    done: 1,
    building: 1,
    verify: 1,
    waiting: 1,
    unplanned: 1,
    left: 4,
    percent: 20,
  });
});

test("milestoneCounts: zero items", () => {
  const counts = milestoneCounts([]);
  expect(counts).toEqual({
    total: 0,
    done: 0,
    building: 0,
    verify: 0,
    waiting: 0,
    unplanned: 0,
    left: 0,
    percent: 0,
  });
});

test("milestoneCounts: one complete row", () => {
  const items: Milestone[] = [makeMilestone({ state: "done", id: "c1" })];
  const counts = milestoneCounts(items);
  expect(counts).toEqual({
    total: 1,
    done: 1,
    building: 0,
    verify: 0,
    waiting: 0,
    unplanned: 0,
    left: 0,
    percent: 100,
  });
});

test("milestoneCounts: 2 of 3 complete gives percent 66 not 67", () => {
  const items: Milestone[] = [
    makeMilestone({ state: "done", id: "p1" }),
    makeMilestone({ state: "done", id: "p2" }),
    makeMilestone({ state: "building", id: "p3" }),
  ];
  const counts = milestoneCounts(items);
  expect(counts.percent).toBe(66);
  expect(counts.done).toBe(2);
  expect(counts.total).toBe(3);
});

test("milestoneCounts: verify row counts as left", () => {
  const items: Milestone[] = [
    makeMilestone({ state: "done", id: "l1" }),
    makeMilestone({ state: "verify", id: "l2" }),
  ];
  const counts = milestoneCounts(items);
  expect(counts.left).toBe(1);
  expect(counts.done).toBe(1);
});

test("milestoneGroups: preserves first-occurrence group order", () => {
  const items: Milestone[] = [
    makeMilestone({ group: "alpha", id: "g1" }),
    makeMilestone({ group: "beta", id: "g2" }),
    makeMilestone({ group: "alpha", id: "g3" }),
    makeMilestone({ group: "gamma", id: "g4" }),
  ];
  const groups = milestoneGroups(items);
  expect(groups).toHaveLength(3);
  expect(groups[0]?.[0]).toBe("alpha");
  expect(groups[1]?.[0]).toBe("beta");
  expect(groups[2]?.[0]).toBe("gamma");
  expect(groups[0]?.[1]).toHaveLength(2);
  expect(groups[0]?.[1][0]?.id).toBe("g1");
  expect(groups[0]?.[1][1]?.id).toBe("g3");
});

test("milestoneGroups: noncontiguous repeated group names preserve first group and item order", () => {
  const items: Milestone[] = [
    makeMilestone({ group: "x", id: "nx1" }),
    makeMilestone({ group: "y", id: "ny1" }),
    makeMilestone({ group: "x", id: "nx2" }),
    makeMilestone({ group: "z", id: "nz1" }),
    makeMilestone({ group: "y", id: "ny2" }),
  ];
  const groups = milestoneGroups(items);
  expect(groups).toHaveLength(3);
  expect(groups[0]?.[0]).toBe("x");
  expect(groups[1]?.[0]).toBe("y");
  expect(groups[2]?.[0]).toBe("z");
  expect(groups[0]?.[1]).toHaveLength(2);
  expect(groups[0]?.[1][0]?.id).toBe("nx1");
  expect(groups[0]?.[1][1]?.id).toBe("nx2");
  expect(groups[1]?.[1]).toHaveLength(2);
  expect(groups[1]?.[1][0]?.id).toBe("ny1");
  expect(groups[1]?.[1][1]?.id).toBe("ny2");
});

test("milestoneGroups: includes __proto__ as ordinary group name", () => {
  const items: Milestone[] = [
    makeMilestone({ group: "__proto__", id: "pp1" }),
    makeMilestone({ group: "normal", id: "nn1" }),
  ];
  const groups = milestoneGroups(items);
  expect(groups).toHaveLength(2);
  expect(groups[0]?.[0]).toBe("__proto__");
  expect(groups[1]?.[0]).toBe("normal");
});

test("selectMilestones: input stays unchanged", () => {
  const items: Milestone[] = [
    makeMilestone({ scope: "first", id: "u1" }),
    makeMilestone({ scope: "full", id: "u2" }),
  ];
  const original = [...items];
  selectMilestones(items, "full");
  expect(items).toEqual(original);
});

test("milestoneCounts: input stays unchanged", () => {
  const items: Milestone[] = [
    makeMilestone({ state: "done", id: "uc1" }),
    makeMilestone({ state: "building", id: "uc2" }),
  ];
  const original = [...items];
  milestoneCounts(items);
  expect(items).toEqual(original);
});

test("milestoneGroups: input stays unchanged", () => {
  const items: Milestone[] = [
    makeMilestone({ group: "ig1", id: "uig1" }),
    makeMilestone({ group: "ig2", id: "uig2" }),
  ];
  const original = [...items];
  milestoneGroups(items);
  expect(items).toEqual(original);
});

test("selectMilestones: returned arrays are new", () => {
  const items: Milestone[] = [
    makeMilestone({ scope: "first", id: "n1" }),
    makeMilestone({ scope: "full", id: "n2" }),
  ];
  const result1 = selectMilestones(items, "full");
  const result2 = selectMilestones(items, "full");
  expect(result1).not.toBe(result2);
});

test("milestoneCounts: returned object is new each time", () => {
  const items: Milestone[] = [makeMilestone({ state: "done", id: "nc1" })];
  const c1 = milestoneCounts(items);
  const c2 = milestoneCounts(items);
  expect(c1).not.toBe(c2);
});

test("milestoneGroups: returned arrays are new each time", () => {
  const items: Milestone[] = [makeMilestone({ group: "ng1", id: "ung1" })];
  const g1 = milestoneGroups(items);
  const g2 = milestoneGroups(items);
  expect(g1).not.toBe(g2);
});

test("MILESTONE_LABELS has all five states", () => {
  expect(MILESTONE_LABELS).toHaveProperty("done");
  expect(MILESTONE_LABELS).toHaveProperty("building");
  expect(MILESTONE_LABELS).toHaveProperty("verify");
  expect(MILESTONE_LABELS).toHaveProperty("waiting");
  expect(MILESTONE_LABELS).toHaveProperty("unplanned");
});
