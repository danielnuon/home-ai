/**
 * @file A restricted view that answers step_up_required offers the passkey, reads once with the
 * proof, then reads again (decision 252).
 */
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { UseQueryResult } from "@tanstack/react-query";
import { afterEach, expect, test, vi } from "vitest";
import { ApiError } from "../api/client";
import { QueryState } from "./QueryState";

const ask = vi.fn<(reason: string) => Promise<string | null>>();
vi.mock("./StepUp", () => ({ useStepUp: () => ask }));

afterEach(() => {
  vi.unstubAllGlobals();
  ask.mockReset();
});

function locked(refetch: () => unknown): UseQueryResult<string> {
  const error = new ApiError(403, "step_up_required", "Confirm with your passkey to open Finance.");
  return { data: undefined, isError: true, error, refetch } as unknown as UseQueryResult<string>;
}

test("unlocking sends the proof on one read, then refetches", async () => {
  const fetch = vi.fn(() => Promise.resolve(new Response("{}", { status: 200 })));
  vi.stubGlobal("fetch", fetch);
  ask.mockResolvedValue("proof-1");
  const refetch = vi.fn();
  render(
    <QueryState query={locked(refetch)} unlockPath="/finance/owner">
      {(data) => data}
    </QueryState>,
  );
  expect(screen.getByRole("status").textContent).toContain("Confirm with your passkey");
  fireEvent.click(screen.getByRole("button", { name: "Unlock with passkey" }));
  await waitFor(() => expect(refetch).toHaveBeenCalledOnce());
  expect(ask).toHaveBeenCalledWith("Confirm with your passkey to open Finance.");
  const [url, init] = fetch.mock.calls[0] as unknown as [string, RequestInit];
  expect(url).toBe("/api/v1/finance/owner");
  expect(init.headers).toEqual({ "X-Step-Up": "proof-1" });
});

test("cancelling the passkey reads nothing", async () => {
  const fetch = vi.fn();
  vi.stubGlobal("fetch", fetch);
  ask.mockResolvedValue(null);
  const refetch = vi.fn();
  render(
    <QueryState query={locked(refetch)} unlockPath="/finance/owner">
      {(data) => data}
    </QueryState>,
  );
  fireEvent.click(screen.getByRole("button", { name: "Unlock with passkey" }));
  await waitFor(() => expect(ask).toHaveBeenCalled());
  expect(fetch).not.toHaveBeenCalled();
  expect(refetch).not.toHaveBeenCalled();
});

test("without an unlock path, step_up_required is an ordinary error", () => {
  render(<QueryState query={locked(() => undefined)}>{(data) => data}</QueryState>);
  expect(screen.getByRole("button", { name: "Try again" })).toBeTruthy();
});
