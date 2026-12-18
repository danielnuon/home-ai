/**
 * @file A held part of a partly built page says "Not built yet" with no Try again (decision 250).
 */
import { render, screen } from "@testing-library/react";
import type { UseQueryResult } from "@tanstack/react-query";
import { expect, test } from "vitest";
import { ApiError } from "../api/client";
import { QueryState } from "./QueryState";

function failed(error: Error): UseQueryResult<string> {
  return {
    data: undefined,
    isError: true,
    error,
    refetch: () => undefined,
  } as unknown as UseQueryResult<string>;
}

test("a not_built answer reads as not built yet, with nothing to retry", () => {
  const error = new ApiError(
    404,
    "not_built",
    "This part of Settings is not built, and no phase of the plan builds it yet.",
  );
  render(<QueryState query={failed(error)}>{(data) => data}</QueryState>);
  expect(screen.getByRole("status").textContent).toContain("Not built yet.");
  expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
});

test("any other failure still offers Try again", () => {
  render(
    <QueryState query={failed(new ApiError(500, "error", "Something went wrong."))}>
      {(data) => data}
    </QueryState>,
  );
  expect(screen.getByRole("button", { name: "Try again" })).toBeTruthy();
});
