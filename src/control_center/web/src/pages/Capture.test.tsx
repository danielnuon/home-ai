/**
 * @file Capture: the button waits for text, the exact JSON is sent, the form clears after a save,
 * and Restricted is never offered.
 */
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import type { AreaCard, AreasOverview } from "../api/types";
import { fakeServer, renderPage } from "../test/render";
import Capture from "./Capture";

const card = (slug: string, name: string): AreaCard => ({
  slug,
  name,
  cls: "internal",
  open_projects: 0,
  overdue: 0,
  due_soon: 0,
  waiting: 0,
  obligations: 0,
  last_activity: null,
  locked: false,
});

const overview: AreasOverview = {
  areas: [card("home-yard", "Home and yard"), card("vehicles", "Vehicles")],
  destinations: [
    { slug: "home-yard", name: "Home and yard", cls: "internal" },
    { slug: "vehicles", name: "Vehicles", cls: "internal" },
    { slug: "side-projects", name: "Side projects", cls: "public" },
  ],
  problems: 0,
  updated: null,
};

const saved = { rel: "captures/oil.md", cls: "internal" };

test("the button is disabled until there is text", async () => {
  fakeServer({ "GET /api/v1/areas": () => overview });
  renderPage(<Capture />);
  const button = await screen.findByRole("button", { name: "Save capture" });
  expect(button).toBeDisabled();
  await userEvent.type(screen.getByLabelText("Text"), "x");
  expect(button).toBeEnabled();
});

test("submitting sends the exact JSON body", async () => {
  const sent = fakeServer({
    "GET /api/v1/areas": () => overview,
    "POST /api/v1/capture": () => saved,
  });
  renderPage(<Capture />);
  await userEvent.type(screen.getByLabelText("Text"), "x");
  await screen.findByRole("button", { name: "Save capture" });
  await userEvent.click(screen.getByRole("button", { name: "Save capture" }));
  await waitFor(() =>
    expect(sent).toHaveBeenCalledWith("POST", "/capture", {
      area: "home-yard",
      cls: "internal",
      text: "x",
      title: "",
    })
  );
});

test("the form clears after a save", async () => {
  fakeServer({
    "GET /api/v1/areas": () => overview,
    "POST /api/v1/capture": () => saved,
  });
  renderPage(<Capture />);
  await userEvent.type(screen.getByLabelText("Text"), "x");
  await userEvent.type(screen.getByLabelText("Title"), "oil change");
  await screen.findByRole("button", { name: "Save capture" });
  await userEvent.click(screen.getByRole("button", { name: "Save capture" }));
  await waitFor(() =>
    expect(screen.getByLabelText("Text")).toHaveValue("")
  );
  await waitFor(() =>
    expect(screen.getByLabelText("Title")).toHaveValue("")
  );
});

test("the area picker shows the correct area", async () => {
  fakeServer({ "GET /api/v1/areas": () => overview });
  renderPage(<Capture />);
  const areaSelect = await screen.findByLabelText("Area");
  expect(areaSelect).toHaveValue("home-yard");
});

test("the class picker shows the correct class", async () => {
  fakeServer({ "GET /api/v1/areas": () => overview });
  renderPage(<Capture />);
  const classSelect = await screen.findByLabelText("Class");
  expect(classSelect).toHaveValue("internal");
});

test("changing the class updates the area picker", async () => {
  fakeServer({ "GET /api/v1/areas": () => overview });
  renderPage(<Capture />);
  const classSelect = await screen.findByLabelText("Class");
  await userEvent.selectOptions(classSelect, "public");
  const areaSelect = await screen.findByLabelText("Area");
  expect(areaSelect).toHaveValue("side-projects");
});

test("the form is valid when an area is selected", async () => {
  fakeServer({ "GET /api/v1/areas": () => overview });
  renderPage(<Capture />);
  const button = await screen.findByRole("button", { name: "Save capture" });
  expect(button).toBeDisabled();
  await userEvent.type(screen.getByLabelText("Text"), "x");
  expect(button).toBeEnabled();
});

test("the form is invalid when no area is selected", async () => {
  const noDestinations: AreasOverview = {
    areas: [],
    destinations: [],
    problems: 0,
    updated: null,
  };
  fakeServer({ "GET /api/v1/areas": () => noDestinations });
  renderPage(<Capture />);
  const button = await screen.findByRole("button", { name: "Save capture" });
  expect(button).toBeDisabled();
  await userEvent.type(screen.getByLabelText("Text"), "x");
  expect(button).toBeDisabled();
});

test("only classes with a destination are offered", async () => {
  const onlyInternal: AreasOverview = {
    areas: [],
    destinations: [
      { slug: "home-yard", name: "Home and yard", cls: "internal" },
    ],
    problems: 0,
    updated: null,
  };
  fakeServer({ "GET /api/v1/areas": () => onlyInternal });
  renderPage(<Capture />);
  const classSelect = await screen.findByLabelText("Class");
  const options = Array.from(classSelect.querySelectorAll("option")).map((o) => o.value);
  expect(options).toEqual(["internal"]);
  const button = screen.getByRole("button", { name: "Save capture" });
  expect(button).toBeDisabled();
  await userEvent.type(screen.getByLabelText("Text"), "x");
  expect(button).toBeEnabled();
});

test("a public destination alone offers only Public", async () => {
  const onlyPublic: AreasOverview = {
    areas: [],
    destinations: [
      { slug: "side-projects", name: "Side projects", cls: "public" },
    ],
    problems: 0,
    updated: null,
  };
  fakeServer({ "GET /api/v1/areas": () => onlyPublic });
  renderPage(<Capture />);
  const classSelect = await screen.findByLabelText("Class");
  const options = Array.from(classSelect.querySelectorAll("option")).map((o) => o.value);
  expect(options).toEqual(["public"]);
  const areaSelect = await screen.findByLabelText("Area");
  expect(areaSelect).toHaveValue("side-projects");
});
