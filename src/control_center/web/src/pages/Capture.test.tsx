/**
 * @file Capture: renders the form, disables the button with empty text, sends the correct JSON,
 * clears on success, and has no Restricted option.
 */
import { screen } from "@testing-library/react";
import { expect, test } from "vitest";
import type { AreasOverview } from "../api/types";
import { fakeServer, renderPage } from "../test/render";
import Capture from "./Capture";

const NOW = new Date().toISOString();

const overview = (overrides: Partial<AreasOverview> = {}): AreasOverview => ({
  areas: [{ slug: "a1", name: "Personal", cls: "public", open_projects: 0, overdue: 0, due_soon: 0, waiting: 0 }],
  problems: 0,
  updated: NOW,
  ...overrides,
});

test("button is disabled with empty text", () => {
  const sent = fakeServer({
    "GET /api/v1/session": () => ({ csrf_token: "test-csrf" }),
    "GET /api/v1/areas": () => overview(),
  });
  renderPage(<Capture />);
  const button = screen.getByRole("button", { name: /save capture/i });
  expect(button).toBeDisabled();
  expect(sent.length).toBe(2);
});

test("submitting sends the exact JSON body", () => {
  const sent = fakeServer({
    "GET /api/v1/session": () => ({ csrf_token: "test-csrf" }),
    "GET /api/v1/areas": () => overview(),
    "POST /api/v1/capture": (req) => ({ rel: "cap-1", cls: "internal" }),
  });
  renderPage(<Capture />);
  const areaSelect = screen.getByLabelText("Area");
  const textArea = screen.getByLabelText("Text");
  const titleInput = screen.getByLabelText("Title");
  const button = screen.getByRole("button", { name: /save capture/i });

  // Select area
  areaSelect.dispatchEvent(new Event("change", { target: { value: "a1" } }));
  // Set title
  titleInput.dispatchEvent(new Event("change", { target: { value: "My note" } }));
  // Set text
  textArea.dispatchEvent(new Event("change", { target: { value: "Hello world" } }));

  expect(button).not.toBeDisabled();
  button.click();

  expect(sent.length).toBe(4);
  const captureReq = sent[3];
  expect(captureReq.method).toBe("POST");
  expect(captureReq.path).toBe("/api/v1/capture");
  expect(captureReq.body).toEqual({ area: "a1", cls: "internal", title: "My note", text: "Hello world" });
});

test("success clears the text", () => {
  const sent = fakeServer({
    "GET /api/v1/session": () => ({ csrf_token: "test-csrf" }),
    "GET /api/v1/areas": () => overview(),
    "POST /api/v1/capture": (req) => ({ rel: "cap-1", cls: "internal" }),
  });
  renderPage(<Capture />);
  const textArea = screen.getByLabelText("Text");
  const titleInput = screen.getByLabelText("Title");
  const button = screen.getByRole("button", { name: /save capture/i });

  textArea.dispatchEvent(new Event("change", { target: { value: "Hello world" } }));
  titleInput.dispatchEvent(new Event("change", { target: { value: "My note" } }));
  button.click();

  // After success, text and title should be cleared
  expect(textArea).toHaveValue("");
  expect(titleInput).toHaveValue("");
});

test("there is no Restricted option", () => {
  const sent = fakeServer({
    "GET /api/v1/session": () => ({ csrf_token: "test-csrf" }),
    "GET /api/v1/areas": () => overview(),
  });
  renderPage(<Capture />);
  const classSelect = screen.getByLabelText("Class");
  const options = classSelect.querySelectorAll("option");
  const values = Array.from(options).map((o) => o.value);
  expect(values).not.toContain("restricted");
  expect(values).toContain("internal");
  expect(values).toContain("public");
});
