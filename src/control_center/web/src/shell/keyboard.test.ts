/**
 * @file Tests for the keyboard watch module.
 */
import { afterEach, expect, test, vi } from "vitest";
import { keyboardInset, takesText, startKeyboardWatch } from "./keyboard";

const savedMatchMedia = window.matchMedia;

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  document.body.innerHTML = "";
  const root = document.documentElement;
  root.removeAttribute("data-keyboard");
  root.style.removeProperty("--keyboard-inset");
  window.matchMedia = savedMatchMedia;
});

test.each([
  [844, 844, 0, 0],
  [844, 500, 0, 344],
  [844, 500, 20, 324],
  [844, 810, 0, 0],
  [844, 804, 0, 40],
  [500, 500, 0, 0],
  [844, 499.6, 0, 344],
])("keyboardInset(%s, %s, %s) -> %s", (layout, viewH, viewT, expected) => {
  expect(keyboardInset(layout, viewH, viewT)).toBe(expected);
});

test("takesText: plain input", () => {
  const el = document.createElement("input");
  expect(takesText(el)).toBe(true);
});

test("takesText: input type=search", () => {
  const el = document.createElement("input");
  el.type = "search";
  expect(takesText(el)).toBe(true);
});

test("takesText: textarea", () => {
  const el = document.createElement("textarea");
  expect(takesText(el)).toBe(true);
});

test("takesText: null", () => {
  expect(takesText(null)).toBe(false);
});

test("takesText: checkbox", () => {
  const el = document.createElement("input");
  el.type = "checkbox";
  expect(takesText(el)).toBe(false);
});

test("takesText: submit", () => {
  const el = document.createElement("input");
  el.type = "submit";
  expect(takesText(el)).toBe(false);
});

test("takesText: readOnly input", () => {
  const el = document.createElement("input");
  el.readOnly = true;
  expect(takesText(el)).toBe(false);
});

test("takesText: disabled textarea", () => {
  const el = document.createElement("textarea");
  el.disabled = true;
  expect(takesText(el)).toBe(false);
});

test("takesText: button", () => {
  const el = document.createElement("button");
  expect(takesText(el)).toBe(false);
});

test("takesText: contentEditable div", () => {
  const div = document.createElement("div");
  Object.defineProperty(div, "isContentEditable", { value: true });
  expect(takesText(div)).toBe(true);
});

test("startKeyboardWatch does nothing without coarse pointer", () => {
  window.matchMedia = vi.fn().mockReturnValue({ matches: false });
  const stop = startKeyboardWatch();
  const input = document.createElement("input");
  document.body.appendChild(input);
  input.focus();
  expect(document.documentElement.hasAttribute("data-keyboard")).toBe(false);
  stop();
});

test("startKeyboardWatch with coarse pointer", () => {
  vi.stubGlobal("requestAnimationFrame", (cb: FrameRequestCallback) => {
    cb(0);
    return 0;
  });
  vi.stubGlobal("cancelAnimationFrame", () => undefined);
  window.matchMedia = vi.fn().mockReturnValue({ matches: true });
  const stop = startKeyboardWatch();
  const input = document.createElement("input");
  document.body.appendChild(input);
  input.focus();
  expect(document.documentElement.hasAttribute("data-keyboard")).toBe(true);
  expect(document.documentElement.style.getPropertyValue("--keyboard-inset")).toBe("0px");
  input.blur();
  expect(document.documentElement.hasAttribute("data-keyboard")).toBe(false);
  stop();
  expect(document.documentElement.style.getPropertyValue("--keyboard-inset")).toBe("");
});

test("startKeyboardWatch measures the covered height against the layout viewport", () => {
  vi.stubGlobal("requestAnimationFrame", (cb: FrameRequestCallback) => {
    cb(0);
    return 0;
  });
  vi.stubGlobal("cancelAnimationFrame", () => undefined);
  vi.stubGlobal("visualViewport", Object.assign(new EventTarget(), { height: 500, offsetTop: 0 }));
  vi.spyOn(document.documentElement, "clientHeight", "get").mockReturnValue(844);
  window.matchMedia = vi.fn().mockReturnValue({ matches: true });
  const stop = startKeyboardWatch();
  const input = document.createElement("input");
  document.body.appendChild(input);
  input.focus();
  expect(document.documentElement.style.getPropertyValue("--keyboard-inset")).toBe("344px");
  stop();
});
