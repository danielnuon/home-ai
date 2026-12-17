/**
 * @file More: every page the phone's bottom bar has no room for is listed once, in a named group,
 * with Settings among them (decision 188).
 */
import { screen, waitFor, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { inNavigation, ROUTES, TAB_PATHS } from "../routes";
import { fakeServer, renderPage } from "../test/render";
import More, { groupPages, MORE_GROUPS } from "./More";

const PLATFORM = {
  overall: { status: "healthy", label: "All running" },
  stopped: false,
  features_on: ["offline_library"],
  badges: { backups: { status: "attention", label: "3" } },
};

test("every page off the bottom bar is in exactly one group", () => {
  const off = ROUTES.filter(
    (page) => inNavigation(page, ["offline_library"]) && !TAB_PATHS.includes(page.path),
  );
  const listed = groupPages(off).flatMap((group) => group.pages.map((page) => page.path));
  expect(listed.sort()).toEqual(off.map((page) => page.path).sort());
  // Every group names a real page, so nothing lands in "Other" today.
  const known = new Set(ROUTES.map((page) => page.path));
  MORE_GROUPS.flatMap((group) => group.paths).forEach((path) => expect(known).toContain(path));
  expect(groupPages(off).map((group) => group.title)).not.toContain("Other");
});

test("More shows the groups, badges and Settings, with Stop all at the top", async () => {
  fakeServer({ "GET /api/v1/platform": () => PLATFORM });
  renderPage(<More />, "/more");

  const system = await screen.findByRole("navigation", { name: "System" });
  const backups = within(system).getByRole("link", { name: /Backups/ });
  await waitFor(() => expect(backups).toHaveTextContent("3"));
  expect(within(system).getByRole("link", { name: "Settings" })).toHaveAttribute(
    "href",
    "/settings",
  );
  expect(await screen.findByRole("button", { name: /Stop all/ })).toBeInTheDocument();
});

test("pages spec v2 drops are off the navigation but keep their addresses", () => {
  const dropped = ["/decisions", "/live", "/work", "/contacts", "/directory", "/spend"];
  const more = ["/maintenance", "/docs", "/library", "/voice"];
  for (const path of [...dropped, ...more]) {
    const page = ROUTES.find((route) => route.path === path);
    expect(page && !inNavigation(page, ["offline_library"]), path).toBe(true);
  }
  expect(TAB_PATHS).toEqual(["/", "/approvals", "/chat", "/personal", "/more"]);
});
