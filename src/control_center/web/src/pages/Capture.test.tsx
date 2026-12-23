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
  problems: 0,
  updated: null,
};

const saved = { rel: "captures/oil.md", cls: "internal" };

test("the button is disabled until there is text", async () => {
  fakeServer({ "GET /api/v1/areas": () => overview });
  renderPage(<Capture />);
  expect(screen.getByRole("heading", { name: "Quick notes" })).toBeVisible();
  const button = await screen.findByRole("button", { name: "Save note" });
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
  await userEvent.selectOptions(await screen.findByLabelText("Area"), "vehicles");
  await userEvent.selectOptions(screen.getByLabelText("Class"), "public");
  await userEvent.type(screen.getByLabelText("Title"), "Oil");
  await userEvent.type(screen.getByLabelText("Text"), "Oil change soon");
  await userEvent.click(screen.getByRole("button", { name: "Save note" }));
  await waitFor(() => expect(sent.some((r) => r.method === "POST")).toBe(true));
  const post = sent.find((r) => r.method === "POST");
  expect(post?.path).toBe("/api/v1/capture");
  expect(post?.body).toEqual({
    area: "vehicles",
    cls: "public",
    title: "Oil",
    text: "Oil change soon",
  });
});

test("a save clears the title and text", async () => {
  fakeServer({ "GET /api/v1/areas": () => overview, "POST /api/v1/capture": () => saved });
  renderPage(<Capture />);
  await userEvent.type(await screen.findByLabelText("Title"), "Oil");
  await userEvent.type(screen.getByLabelText("Text"), "Oil change soon");
  await userEvent.click(screen.getByRole("button", { name: "Save note" }));
  await waitFor(() => expect(screen.getByLabelText("Text")).toHaveValue(""));
  expect(screen.getByLabelText("Title")).toHaveValue("");
});

test("Restricted is never offered", async () => {
  fakeServer({ "GET /api/v1/areas": () => overview });
  renderPage(<Capture />);
  const options = Array.from((await screen.findByLabelText("Class")).querySelectorAll("option"));
  expect(options.map((o) => o.value)).toEqual(["internal", "public"]);
});
