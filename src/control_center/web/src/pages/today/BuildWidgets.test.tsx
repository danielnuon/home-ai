/**
 * @file Today's temporary System build widget (decision 249): the phase in focus and every phase on
 * the rail in words.
 */
import { screen, within } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import type { BuildProgress } from "../../api/types";
import { media } from "../../design/motion";
import { fakeServer, renderPage } from "../../test/render";
import SystemBuild from "../SystemBuild";
import { TemporaryWidget } from "./BuildWidgets";

const progress: BuildProgress = {
  updated: "2026-12-11",
  focus: { phase: "11", slice: "11.2", title: "Work items on the boards", note: "" },
  next: ["11.4 no code before G4"],
  phases: [
    {
      id: "1",
      name: "Core services",
      about: "What it builds.",
      state: "done",
      slices_done: null,
      slices_total: null,
      note: "",
    },
    {
      id: "7",
      name: "Voice",
      about: "What it builds.",
      state: "optional",
      slices_done: null,
      slices_total: null,
      note: "",
    },
    {
      id: "11",
      name: "Development pipeline",
      about: "What it builds.",
      state: "building",
      slices_done: 2,
      slices_total: 11,
      note: "",
    },
    {
      id: "12",
      name: "Ideation pipeline",
      about: "What it builds.",
      state: "waiting",
      slices_done: 1,
      slices_total: 5,
      note: "",
    },
  ],
};

/** jsdom matches no media query, which is the phone; this switches the layout to desktop. */
function desktop(on: boolean) {
  for (const query of ["(min-width: 600px)", "(min-width: 1181px)"]) {
    (media(query) as { matches: boolean }).matches = on;
  }
}

afterEach(() => desktop(false));

test("System build names the focus, counts required phases and puts each phase in words", async () => {
  desktop(true);
  fakeServer({ "GET /api/v1/build-progress": () => progress });
  renderPage(<TemporaryWidget />);
  const widget = (await screen.findByRole("heading", { name: "System build" })).closest(
    "section",
  ) as HTMLElement;
  expect(within(widget).getByText("Work items on the boards")).toBeInTheDocument();
  expect(within(widget).getByText(/Phase 11, slice 11\.2/)).toBeInTheDocument();
  // The optional phase is left out of the count: one done of three required.
  expect(within(widget).getByText("1 of 3 phases done")).toBeInTheDocument();
  const rail = within(widget).getByRole("list", { name: "Build phases" });
  expect(within(rail).getByText("Phase 11 Development pipeline: being built, 2 of 11 slices"));
  expect(within(rail).getByText("Phase 7 Voice: optional, not scheduled")).toBeInTheDocument();
  expect(within(widget).getByText("11.4 no code before G4")).toBeInTheDocument();
});

test("on a phone the widget takes its short form", async () => {
  fakeServer({ "GET /api/v1/build-progress": () => progress });
  renderPage(<TemporaryWidget />);
  expect(await screen.findByText("1 of 3 phases")).toBeInTheDocument();
  expect(screen.getByRole("list", { name: "Build phases" })).toBeInTheDocument();
  expect(screen.queryByText("11.4 no code before G4")).toBeNull();
});

test("the System build page says what each phase builds, grouped by state, the focus first", async () => {
  fakeServer({ "GET /api/v1/build-progress": () => progress });
  renderPage(<SystemBuild />, "/build-progress");
  const building = (await screen.findByRole("heading", { name: "Being built" })).closest(
    "section",
  ) as HTMLElement;
  const focus = within(building).getByRole("article", { name: "Phase 11" });
  expect(within(focus).getByText("Building now")).toBeInTheDocument();
  expect(within(focus).getByText("2 of 11 slices merged")).toBeInTheDocument();
  const done = screen.getByRole("heading", { name: "Done" }).closest("section") as HTMLElement;
  expect(within(done).getByRole("article", { name: "Phase 1" })).toHaveTextContent("Core services");
  expect(screen.getAllByText("What it builds.")).toHaveLength(4);
  expect(screen.getByRole("heading", { name: "Optional, off by default" })).toBeInTheDocument();
  expect(screen.queryByRole("button")).toBeNull();
});

test("the widget opens the System build page", async () => {
  desktop(true);
  fakeServer({ "GET /api/v1/build-progress": () => progress });
  renderPage(<TemporaryWidget />);
  expect(await screen.findByRole("link", { name: /System build/ })).toHaveAttribute(
    "href",
    "/build-progress",
  );
});
