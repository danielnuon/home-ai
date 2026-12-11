/**
 * @file Pull to refresh (decision 245): the rubber band, and a pull at the top that moves the
 * page and refreshes only once it has come far enough.
 */
import { QueryClient } from "@tanstack/react-query";
import { act, waitFor } from "@testing-library/react";
import { useRef } from "react";
import { afterEach, expect, test, vi } from "vitest";
import { renderPage } from "../test/render";
import { PullToRefresh, resist } from "./PullToRefresh";

test.each([
  [-20, 0],
  [0, 0],
])("resist(%s) is %s", (finger, page) => {
  expect(resist(finger)).toBe(page);
});

test("the rubber band always moves the page less than the finger, more for a longer pull, and never past 128 px", () => {
  let last = 0;
  for (const finger of [1, 10, 40, 100, 200, 400, 1000, 5000]) {
    const page = resist(finger);
    expect(page).toBeGreaterThan(last);
    expect(page).toBeLessThan(finger);
    expect(page).toBeLessThanOrEqual(128);
    last = page;
  }
});

function Frame() {
  const page = useRef<HTMLElement>(null);
  return (
    <>
      <PullToRefresh target={page} />
      <main ref={page}>Page</main>
    </>
  );
}

function mainOf(): HTMLElement {
  const main = document.querySelector("main");
  if (!main) throw new Error("no main");
  return main;
}

function touch(type: string, y?: number) {
  const event = new Event(type);
  Object.defineProperty(event, "touches", { value: y === undefined ? [] : [{ clientY: y }] });
  act(() => {
    window.dispatchEvent(event);
  });
}

function pull(to: number) {
  touch("touchstart", 100);
  for (let y = 100; y <= to; y += 20) touch("touchmove", y);
  touch("touchend");
}

afterEach(() => {
  vi.restoreAllMocks();
  document.documentElement.scrollTop = 0;
});

test("a long pull at the top moves the page down and refreshes", async () => {
  const refresh = vi.spyOn(QueryClient.prototype, "invalidateQueries");
  renderPage(<Frame />);
  const page = mainOf();
  touch("touchstart", 100);
  for (let y = 100; y <= 400; y += 20) touch("touchmove", y);
  expect(page.style.transform).toMatch(/^translateY\(\d+(\.\d+)?px\)$/);
  touch("touchend");
  await waitFor(() => expect(refresh).toHaveBeenCalledTimes(1));
});

test("a short pull springs back without refreshing", async () => {
  const refresh = vi.spyOn(QueryClient.prototype, "invalidateQueries");
  renderPage(<Frame />);
  pull(140);
  await waitFor(() => expect(mainOf().style.transform).toBe(""));
  expect(refresh).not.toHaveBeenCalled();
});

test("no pull starts while the page is scrolled down or the keyboard is up", () => {
  const refresh = vi.spyOn(QueryClient.prototype, "invalidateQueries");
  renderPage(<Frame />);
  document.documentElement.scrollTop = 200;
  pull(400);
  document.documentElement.scrollTop = 0;
  document.documentElement.setAttribute("data-keyboard", "");
  pull(400);
  document.documentElement.removeAttribute("data-keyboard");
  expect(mainOf().style.transform).toBe("");
  expect(refresh).not.toHaveBeenCalled();
});
