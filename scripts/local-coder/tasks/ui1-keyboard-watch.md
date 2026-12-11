---
id: ui1-keyboard-watch
kind: boilerplate
priority: 1
max_attempts: 2
allowed_paths:
  - src/control_center/web/src/shell/keyboard.ts
  - src/control_center/web/src/shell/keyboard.test.ts
  - src/control_center/web/src/shell/AppShell.tsx
  - src/control_center/web/index.html
checks:
  - python -c "import pathlib as p; s=p.Path('src/control_center/web/src/shell/keyboard.ts').read_text(); [s.index(n) for n in ('export function keyboardInset','export function takesText','export function startKeyboardWatch','data-keyboard','--keyboard-inset','visualViewport')]"
  - python -c "import pathlib as p; s=p.Path('src/control_center/web/src/shell/keyboard.test.ts').read_text(); assert s.count('test(') + s.count('test.each(') >= 6, 'need 6 tests'"
  - python -c "import pathlib as p; s=p.Path('src/control_center/web/src/shell/AppShell.tsx').read_text(); s.index('useEffect(startKeyboardWatch, [])'); s.index('from \"./keyboard\"')"
  - python -c "import pathlib as p; s=p.Path('src/control_center/web/index.html').read_text(); s.index('interactive-widget=resizes-content')"
---
# Mark the page while the phone's on-screen keyboard is up

## Goal
On a phone, Brain's bottom bar and Wayfinder button stay on screen above the keyboard and the
message box floats far above it (Danny's screenshots, 2026-12-10). Apple's apps let the keyboard
cover the tab bar and put the text field directly on the keyboard. The CSS for that comes in a
later task (ui2); this task adds the signal it needs: `<html data-keyboard>` while a text field
has focus on a touch screen, and `--keyboard-inset` = how many px of the layout viewport the
keyboard covers. The sandbox has no Node, so write the code exactly as given; Claude runs vitest,
tsc and eslint in review.

Read only `src/control_center/web/src/shell/AppShell.tsx` and
`src/control_center/web/index.html`. Do not read other files.

## Do
1. Create `src/control_center/web/src/shell/keyboard.ts` with exactly this content:

```ts
/**
 * @file The phone's on-screen keyboard (decision 244). While a text field has focus on a touch
 * screen, `<html>` carries `data-keyboard`, so the bottom bar and the Wayfinder button step out
 * of the way the way a phone app's tab bar sits under the keyboard, and `--keyboard-inset` says
 * how many px of the page the keyboard covers, so the message box can rest right on top of it.
 *
 * The inset is measured against the layout viewport (`clientHeight` of `<html>`, which neither
 * the keyboard nor pinch zoom changes; `innerHeight` follows the visual viewport in WebKit). It is
 * 0 where the page itself shrinks for the keyboard (Chrome with
 * `interactive-widget=resizes-content`, and, as Danny's screenshots suggest, the installed app on
 * iOS), and the covered height where only the visual viewport shrinks (Safari in a tab).
 *
 * Known limit: the mark follows focus, so a field that keeps focus with a hardware keyboard (an
 * iPad in a phone-width split view) also hides the bar until focus leaves it.
 */

/** Input types that never bring up a keyboard. */
const NO_KEYBOARD = new Set([
  "button",
  "checkbox",
  "color",
  "file",
  "hidden",
  "image",
  "radio",
  "range",
  "reset",
  "submit",
]);

/** Below this the covered height is a toolbar or rounding, not a keyboard. */
const MIN_INSET = 40;

/** How many px of the layout viewport the keyboard covers: 0 when it covers none of it. */
export function keyboardInset(layoutHeight: number, viewHeight: number, viewTop: number): number {
  const covered = Math.round(layoutHeight - viewHeight - viewTop);
  return covered >= MIN_INSET ? covered : 0;
}

/** Whether focusing this element brings up the keyboard. */
export function takesText(element: Element | null): boolean {
  if (element instanceof HTMLTextAreaElement) return !element.readOnly && !element.disabled;
  if (element instanceof HTMLInputElement) {
    return !element.readOnly && !element.disabled && !NO_KEYBOARD.has(element.type);
  }
  return element instanceof HTMLElement && element.isContentEditable === true;
}

/**
 * Keeps `data-keyboard` and `--keyboard-inset` on `<html>` up to date. Touch screens only: a
 * mouse and keyboard never cover the page. Returns the function that stops it and clears both.
 */
export function startKeyboardWatch(): () => void {
  const touch = window.matchMedia?.("(pointer: coarse)").matches ?? false;
  if (!touch) return () => undefined;
  const root = document.documentElement;
  const view = window.visualViewport;
  let frame = 0;
  const update = () => {
    frame = 0;
    const open = takesText(document.activeElement);
    const layout = root.clientHeight;
    const inset = open && view ? keyboardInset(layout, view.height, view.offsetTop) : 0;
    root.toggleAttribute("data-keyboard", open);
    root.style.setProperty("--keyboard-inset", `${inset}px`);
  };
  // Focus moves and the viewport resizes in bursts; one update per frame is enough.
  const schedule = () => {
    if (!frame) frame = requestAnimationFrame(update);
  };
  document.addEventListener("focusin", schedule);
  document.addEventListener("focusout", schedule);
  view?.addEventListener("resize", schedule);
  view?.addEventListener("scroll", schedule);
  update();
  return () => {
    cancelAnimationFrame(frame);
    document.removeEventListener("focusin", schedule);
    document.removeEventListener("focusout", schedule);
    view?.removeEventListener("resize", schedule);
    view?.removeEventListener("scroll", schedule);
    root.removeAttribute("data-keyboard");
    root.style.removeProperty("--keyboard-inset");
  };
}
```

2. Create `src/control_center/web/src/shell/keyboard.test.ts` (vitest, jsdom, globals on). Start
   it with a `@file` doc comment, import `{ afterEach, expect, test, vi }` from "vitest" and the
   three functions from "./keyboard". Write these tests:
   - `test.each` for `keyboardInset`: `(844, 844, 0) -> 0`, `(844, 500, 0) -> 344`,
     `(844, 500, 20) -> 324`, `(844, 810, 0) -> 0` (34 px is under the 40 px floor),
     `(844, 804, 0) -> 40` (exactly the floor counts), `(500, 500, 0) -> 0`,
     `(844, 499.6, 0) -> 344` (rounded).
   - `takesText`: true for a plain `<input>`, `<input type="search">`, `<textarea>`; false for
     `null`, `<input type="checkbox">`, `<input type="submit">`, a `readOnly` input, a `disabled`
     textarea, and a `<button>`. Build each with `document.createElement`.
   - `takesText` is true for a `<div>` whose `isContentEditable` is true. jsdom does not compute
     `isContentEditable`, so set it with
     `Object.defineProperty(div, "isContentEditable", { value: true })`.
   - `startKeyboardWatch` does nothing without a coarse pointer: stub
     `window.matchMedia = vi.fn().mockReturnValue({ matches: false })`, start it, focus an input
     attached to `document.body`, and expect `document.documentElement.hasAttribute("data-keyboard")`
     to be false.
   - With a coarse pointer (`matches: true`): stub `requestAnimationFrame` to run its callback at
     once (`vi.stubGlobal("requestAnimationFrame", (cb: FrameRequestCallback) => { cb(0); return 0; })`)
     and `vi.stubGlobal("cancelAnimationFrame", () => undefined)`; start the watch; focus an
     input in the body: `data-keyboard` is set and `--keyboard-inset` reads `"0px"` (jsdom has
     no `visualViewport`); blur it: the attribute is gone. Then call the stop function and expect
     the `--keyboard-inset` property to be `""`.
   - In `afterEach`: `vi.unstubAllGlobals()`, `vi.restoreAllMocks()`, empty `document.body`,
     remove `data-keyboard` and the `--keyboard-inset` property from `document.documentElement`.
     Assign `window.matchMedia` back to the value saved at the top of the file.

3. In `src/control_center/web/src/shell/AppShell.tsx`: add
   `import { startKeyboardWatch } from "./keyboard";` with the other `./` imports (alphabetical:
   after `./Help`), and add `useEffect(startKeyboardWatch, []);` on the line after
   `useEffect(startScrollLight, []);`.

4. In `src/control_center/web/index.html` (not `preview.html`, which runs inside a frame), change the viewport meta content to
   `width=device-width, initial-scale=1, viewport-fit=cover, interactive-widget=resizes-content`,
   written over several lines as prettier does:
   ```html
       <meta
         name="viewport"
         content="width=device-width, initial-scale=1, viewport-fit=cover, interactive-widget=resizes-content"
       />
   ```

## Do not
Change any other file, the code in step 1, or any other line of AppShell.tsx. Use two-space
indent, double quotes and semicolons, lines under 100 characters.

## Done when
Every command under `checks` passes.
