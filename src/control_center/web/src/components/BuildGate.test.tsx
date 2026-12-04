/**
 * @file Which page area a route belongs to, for the installed Brain's "Not built yet" flags.
 */
import { describe, expect, it } from "vitest";
import type { AreaStatus } from "../api/types";
import { areaFor } from "./BuildGate";

const area = (path: string): AreaStatus => ({
  path,
  name: path,
  status: "not_built",
  phase: "Phase 9",
  note: "",
});
const AREAS = [area("/"), area("/personal"), area("/work"), area("/settings")];

describe("areaFor", () => {
  it("matches Today only at the root", () => {
    expect(areaFor("/", AREAS)?.path).toBe("/");
    expect(areaFor("/chat", AREAS)).toBeUndefined();
  });

  it("gives a nested page its parent's area", () => {
    expect(areaFor("/personal/:domain", AREAS)?.path).toBe("/personal");
    expect(areaFor("/work/items/:id", AREAS)?.path).toBe("/work");
  });
});
