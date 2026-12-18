/**
 * @file Personas (decision 258): one row per persona file linking to its page, refused files
 * listed, and the persona page's limits, tools and prompt; read-only.
 */
import { screen } from "@testing-library/react";
import { Route, Routes } from "react-router-dom";
import { expect, test } from "vitest";
import type { PersonaCard, PersonaDetail as Detail } from "../api/types";
import { fakeServer, renderPage } from "../test/render";
import PersonaDetail, { limits } from "./PersonaDetail";
import Personas, { personaLine, personaRow } from "./Personas";

const card = (overrides: Partial<PersonaCard> = {}): PersonaCard => ({
  id: "arc-1-blueprint",
  name: "Blueprint",
  profile: "P07",
  class_max: "internal",
  model_family: "REASON",
  burst: false,
  context_cap: null,
  grants: ["fs.list", "fs.read"],
  ...overrides,
});

const detail = (overrides: Partial<Detail> = {}): Detail => ({
  ...card(),
  prompt: "You are **Blueprint**.",
  ...overrides,
});

test("personaLine names family, class, tool count and burst", () => {
  expect(personaLine(card())).toBe("REASON · up to Internal · 2 tools");
  expect(personaLine(card({ grants: ["fs.read"], burst: true, class_max: "public" }))).toBe(
    "REASON · up to Public · 1 tool · burst",
  );
});

test("personaRow links to the persona and shows its profile", () => {
  const row = personaRow(card());
  expect(row.href).toBe("/personas/arc-1-blueprint");
  expect(row.status?.label).toBe("P07");
});

test("limits spell out burst and the context cap", () => {
  expect(limits(detail())).toContainEqual(["Burst lane", "Local only"]);
  expect(limits(detail())).toContainEqual(["Context cap", "Family default"]);
  expect(limits(detail({ burst: true, context_cap: 32768 }))).toEqual(
    expect.arrayContaining([
      ["Burst lane", "Allowed for public jobs"],
      ["Context cap", "32768 tokens"],
    ]),
  );
});

test("lists personas and files that don't load", async () => {
  fakeServer({
    "GET /api/v1/personas": () => ({
      personas: [card()],
      unreadable: [{ file: "bad.md", reason: "unknown key: colour" }],
    }),
  });
  renderPage(<Personas />);
  expect(await screen.findByRole("link", { name: /Blueprint/ })).toHaveAttribute(
    "href",
    "/personas/arc-1-blueprint",
  );
  expect(screen.getByText("bad.md")).toBeInTheDocument();
  expect(screen.getByText("unknown key: colour")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /edit|save|delete/i })).not.toBeInTheDocument();
});

test("the persona page shows limits, tools and the prompt as Markdown", async () => {
  fakeServer({ "GET /api/v1/personas/arc-1-blueprint": () => detail() });
  renderPage(
    <Routes>
      <Route path="/personas/:id" element={<PersonaDetail />} />
    </Routes>,
    "/personas/arc-1-blueprint",
  );
  expect(await screen.findByRole("heading", { name: "Blueprint", level: 1 })).toBeInTheDocument();
  expect(screen.getByText("fs.list · fs.read")).toBeInTheDocument();
  expect(screen.getByText("Blueprint", { selector: "strong" })).toBeInTheDocument();
});
