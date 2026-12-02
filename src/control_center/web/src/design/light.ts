/**
 * @file Moves the scroll light (spec 7.12, "Light"; styled in `light.css`).
 *
 * The light belongs to whatever is scrolling. For the page it sits on the right edge of the
 * screen at the height a scrollbar's thumb would be: at the top when the page is at its top, at
 * the bottom when it is at its end. For a box that scrolls on its own, such as the sidebar's list
 * of pages, it sits on that box's right edge instead and only that box's surfaces catch it, so
 * scrolling the sidebar never lights the page. Scroll events only ask for a frame; each frame
 * writes the light's place on the element that scrolled and marks it as scrolling until it has
 * been still for a moment. Nothing runs when motion or transparency is reduced.
 */

const SETTLE_MS = 600;
/** Keeps the light's centre this far inside the top and bottom of what scrolls, in px. */
const MARGIN = 48;

/** The page's scroller: the window, or `#root` where the preview scrolls inside it. */
function isPage(element: HTMLElement): boolean {
  return (
    element === document.documentElement ||
    element === document.body ||
    element === document.scrollingElement ||
    element.id === "root"
  );
}

/** Where the light shines for a scroll on `element`, and the element its surfaces are under. */
function place(element: HTMLElement): { lit: HTMLElement; x: string; y: number } {
  const range = element.scrollHeight - element.clientHeight;
  const progress = range > 0 ? element.scrollTop / range : 0;
  if (isPage(element)) {
    const height = window.innerHeight;
    return {
      lit: document.documentElement,
      x: "100%",
      y: MARGIN + progress * (height - 2 * MARGIN),
    };
  }
  const box = element.getBoundingClientRect();
  const margin = Math.min(MARGIN, box.height / 4);
  return {
    lit: element,
    x: `${Math.round(box.right)}px`,
    y: box.top + margin + progress * (box.height - 2 * margin),
  };
}

/** Starts the light; returns a function that stops it. */
export function startScrollLight(): () => void {
  const quiet = window.matchMedia?.(
    "(prefers-reduced-motion: reduce), (prefers-reduced-transparency: reduce)",
  );
  if (!quiet || quiet.matches) return () => undefined;
  const root = document.documentElement;
  let frame = 0;
  let settle = 0;
  let source: HTMLElement = root;
  let lit: HTMLElement = root;

  const draw = () => {
    frame = 0;
    const at = place(source);
    at.lit.style.setProperty("--light-x", at.x);
    at.lit.style.setProperty("--light-y", `${Math.round(at.y)}px`);
  };
  const onScroll = (event: Event) => {
    source = event.target instanceof HTMLElement ? event.target : root;
    const next = place(source).lit;
    if (next !== lit) {
      lit.removeAttribute("data-scrolling");
      lit = next;
    }
    if (!frame) frame = requestAnimationFrame(draw);
    lit.toggleAttribute("data-scrolling", true);
    window.clearTimeout(settle);
    const settling = lit;
    settle = window.setTimeout(() => settling.removeAttribute("data-scrolling"), SETTLE_MS);
  };

  draw();
  document.addEventListener("scroll", onScroll, { passive: true, capture: true });
  return () => {
    document.removeEventListener("scroll", onScroll, { capture: true });
    cancelAnimationFrame(frame);
    window.clearTimeout(settle);
    lit.removeAttribute("data-scrolling");
  };
}
