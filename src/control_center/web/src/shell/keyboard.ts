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
