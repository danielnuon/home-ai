/**
 * @file A page that can't load recovers by itself when safe, and never shows the router's
 * developer screen.
 */
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { lazy, Suspense } from "react";
import { createMemoryRouter, Outlet, RouterProvider } from "react-router-dom";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { ROUTE_TREE } from "../App";
import { PageError } from "./PageError";
import { loadPage } from "./pageLoad";

const reload = vi.fn();
const answer = vi.fn<() => Promise<Response>>();
const failing = () => Promise.reject(new TypeError("Importing a module script failed."));

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  vi.spyOn(console, "error").mockImplementation(() => undefined);
  sessionStorage.clear();
  reload.mockClear();
  answer.mockReset().mockImplementation(() => Promise.resolve(new Response("{}")));
  vi.stubGlobal("fetch", answer);
  vi.stubGlobal("location", { pathname: "/broken", search: "?q=kept", reload });
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

/** Opens a page that fails, in a frame whose search field holds `typed`. */
async function open(page = failing as () => Promise<never>, typed = "") {
  const Broken = lazy(() => loadPage(page));
  const frame = (
    <>
      <input aria-label="Search" defaultValue={typed} />
      <Suspense fallback={null}>
        <Outlet />
      </Suspense>
    </>
  );
  const children = [{ path: "/broken", element: <Broken />, errorElement: <PageError /> }];
  const router = createMemoryRouter([{ element: frame, children }], {
    initialEntries: ["/broken"],
  });
  render(<RouterProvider router={router} />);
  // The failure shows first; only then do the waits for an answer start.
  await act(() => vi.advanceTimersByTimeAsync(10));
  await act(() => vi.advanceTimersByTimeAsync(20_000));
}

test("a page whose file is gone reloads once, then says so instead of looping", async () => {
  await open();
  expect(reload).toHaveBeenCalledTimes(1);
  await open();
  expect(reload).toHaveBeenCalledTimes(1);
  expect(screen.getByRole("alert")).toHaveTextContent("still didn't open after a reload");
  expect(screen.queryByText(/Hey developer|module script/)).toBeNull();
});

test("a page that loads again may recover again after the next update", async () => {
  await open();
  await loadPage(() => Promise.resolve({ default: () => null }));
  await open();
  expect(reload).toHaveBeenCalledTimes(2);
});

test("typed words stop the reload until the Owner asks for it", async () => {
  await open(undefined, "half a thought");
  expect(reload).not.toHaveBeenCalled();
  expect(screen.getByLabelText("Search")).toHaveValue("half a thought");
  await userEvent.click(screen.getByRole("button", { name: "Reload" }));
  await vi.waitFor(() => expect(reload).toHaveBeenCalledTimes(1));
});

test("a search already in the address does not stop the reload", async () => {
  await open(undefined, "kept");
  expect(reload).toHaveBeenCalledTimes(1);
});

test("with Brain unreachable it stays put, and recovers when the connection returns", async () => {
  answer.mockImplementation(() => Promise.reject(new TypeError("Load failed")));
  await open();
  expect(reload).not.toHaveBeenCalled();
  expect(screen.getByRole("alert")).toHaveTextContent("Brain can't be reached");
  answer.mockImplementation(() => Promise.resolve(new Response("{}")));
  window.dispatchEvent(new Event("online"));
  await vi.waitFor(() => expect(reload).toHaveBeenCalledTimes(1));
});

test("without session storage it never reloads by itself", async () => {
  vi.stubGlobal("sessionStorage", undefined);
  await open();
  expect(reload).not.toHaveBeenCalled();
  expect(screen.getByRole("alert")).toBeInTheDocument();
});

test("a page that breaks while running gets a plain message, not a reload", async () => {
  const Breaks = () => {
    throw new Error("boom");
  };
  await open(() => Promise.resolve({ default: Breaks }) as Promise<never>);
  expect(reload).not.toHaveBeenCalled();
  expect(screen.getByRole("alert")).toHaveTextContent("Something went wrong on this page");
});

test("the shell and every page have an error element", () => {
  const [shell] = ROUTE_TREE;
  expect(shell?.errorElement).toBeDefined();
  const pages = (shell?.children ?? []).filter((page) => page.path !== "*");
  expect(pages.filter((page) => !page.errorElement)).toEqual([]);
});
