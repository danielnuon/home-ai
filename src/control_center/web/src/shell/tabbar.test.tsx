/**
 * @file The phone's bar steps back while the Owner scrolls down and returns on the way up, and
 * the status strip names live work and opens Work (decision 205).
 */
import { act, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test } from "vitest";
import { fakeServer, renderPage } from "../test/render";
import { TabBar } from "./Navigation";

const page = document.documentElement;

function setup(path = "/") {
  fakeServer({
    "GET /api/v1/today": () => ({
      tasks: [{ session_state: "running" }, { session_state: "running" }],
      blocked_threads: 1,
      review_ready_threads: 0,
    }),
  });
  Object.defineProperty(page, "scrollHeight", { configurable: true, value: 3000 });
  Object.defineProperty(page, "clientHeight", { configurable: true, value: 800 });
  page.scrollTop = 0;
  renderPage(<TabBar />, path);
}

function scrollTo(top: number) {
  act(() => {
    page.scrollTop = top;
    document.dispatchEvent(new Event("scroll"));
  });
}

afterEach(() => {
  page.scrollTop = 0;
});

test("scrolling down steps the bar back to the current tab, and scrolling up brings it back", async () => {
  setup("/directory");
  const bar = screen.getByRole("navigation", { name: "Main" });
  await screen.findByRole("link", { name: "2 working, 1 blocked, open Work" });

  scrollTo(200);
  expect(bar).toHaveAttribute("data-back");
  expect(screen.getByRole("button", { name: "Directory, show all tabs" })).toBeInTheDocument();

  // Stepped back, the strip crossfades to its marks-only wording (shell.css, by data-back); its
  // name keeps the words.
  const strip = screen.getByRole("link", { name: "2 working, 1 blocked, open Work" });
  expect(strip.closest(".tab-strip")).toHaveAttribute("data-back");
  expect(strip.querySelector(".tab-strip-short")).toHaveTextContent("◐ 2 · ■ 1");
  expect(strip.querySelector(".tab-strip-short")).not.toHaveTextContent("working");

  scrollTo(120);
  expect(bar).not.toHaveAttribute("data-back");
});

test("tapping the current tab while the bar has stepped back brings every tab back", async () => {
  setup("/directory");
  scrollTo(200);

  await userEvent.click(screen.getByRole("button", { name: "Directory, show all tabs" }));
  expect(screen.getByRole("navigation", { name: "Main" })).not.toHaveAttribute("data-back");
});

test("the status strip counts live work and opens Work", async () => {
  setup("/");
  const strip = await screen.findByRole("link", { name: "2 working, 1 blocked, open Work" });
  expect(strip).toHaveAttribute("href", "/work");
  expect(strip).not.toHaveTextContent("to review");
});

test("the status strip stays off Work, where it would repeat the page", async () => {
  setup("/work");
  await screen.findByRole("link", { name: /Work/ });
  expect(screen.queryByText(/working/)).not.toBeInTheDocument();
});
