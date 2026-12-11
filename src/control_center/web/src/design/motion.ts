/**
 * @file The one module that names the animation library (spec 17.18, design practice 8), and the
 * reduced-motion preference.
 *
 * Components import `m`, `AnimatePresence` and the providers from here, so replacing Motion
 * changes this file and the props those components pass, not every import in the app.
 *
 * The engine (`motionFeatures`) is in the initial bundle. It is not loaded lazily, though that
 * would save first-paint bytes (spec 7.17): until the engine arrives, `m` elements stay in their
 * *initial* state, which for sheets and toasts is invisible. A chunk that failed to load (a stale
 * tab after a deploy, a dropped connection) would hide the passkey and veto sheets, so the gate's
 * prompts must not depend on a second request (17.15). It is `domMax` rather than the smaller
 * `domAnimation` because toasts use layout animation.
 */
import { useCallback, useSyncExternalStore, type RefCallback } from "react";

export {
  AnimatePresence,
  animate,
  LazyMotion,
  MotionConfig,
  domMax as motionFeatures,
  m,
  useMotionValue,
  useSpring,
  useTransform,
  type PanInfo,
} from "motion/react";

/** The one easing curve: a quick start that settles gently (spec 7.14). */
export const EASE = [0.2, 0.8, 0.2, 1] as const;

/** The one spring: it settles without bounce (spec 7.14), for sheets and anything that moves. */
export const SETTLE = { type: "spring", stiffness: 380, damping: 40 } as const;

/**
 * How content arrives: a short rise and fade, opacity and transform only, so it runs on the
 * compositor (7.14, "nothing pops in").
 */
export const ARRIVE = {
  initial: { opacity: 0, y: 8 },
  animate: { opacity: 1, y: 0 },
  transition: { duration: 0.24, ease: EASE },
} as const;

/** How content goes: a plain fade, quicker than its arrival, so the next thing is not kept waiting. */
export const FADE = { opacity: 0, transition: { duration: 0.16, ease: EASE } } as const;

/**
 * How a card joins a list that a filter just widened: it fades in from slightly smaller where it
 * will sit, while the cards already there glide aside (decision 128).
 */
export const ENTER = {
  initial: { opacity: 0, scale: 0.98 },
  animate: { opacity: 1, scale: 1 },
} as const;

/** How a card leaves a list: it fades and settles back while the rest close the gap. */
export const LEAVE = {
  opacity: 0,
  scale: 0.98,
  transition: { duration: 0.16, ease: EASE },
} as const;

const REDUCE = "(prefers-reduced-motion: reduce)";

const queries = new Map<string, MediaQueryList>();

/**
 * One `MediaQueryList` per query, kept: asking the browser for a new one on every render showed
 * up as a cost of its own while a busy page sat idle (decision 204).
 */
export function media(query: string): MediaQueryList {
  let list = queries.get(query);
  if (!list) {
    list = window.matchMedia(query);
    queries.set(query, list);
  }
  return list;
}

function subscribe(onChange: () => void): () => void {
  const query = media(REDUCE);
  query.addEventListener("change", onChange);
  return () => query.removeEventListener("change", onChange);
}

/** Whether the person has asked their device for less motion. */
export function usePrefersReducedMotion(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => media(REDUCE).matches,
    () => false,
  );
}

/** Leaves a faded copy of `node` where it was, for the moment React removes the original. */
function handOff(node: HTMLElement) {
  // The original goes in the same frame as its owner; the copy is what the Owner sees leave.
  node.dataset.motion = "handed-off";
  const ghost = node.cloneNode(true) as HTMLElement;
  ghost.setAttribute("aria-hidden", "true");
  ghost.dataset.motion = "leaving";
  ghost.inert = true;
  ghost.style.pointerEvents = "none";
  document.body.append(ghost);
  const frames: Keyframe[] = media(REDUCE).matches
    ? [{ opacity: 1 }, { opacity: 0 }]
    : [
        { opacity: 1, transform: "none" },
        { opacity: 0, transform: "translateY(8px)" },
      ];
  const fade = ghost.animate?.(frames, { duration: 180, easing: "ease-out", fill: "forwards" });
  if (fade) fade.onfinish = () => ghost.remove();
  else ghost.remove();
}

/**
 * Lets a layer (a sheet, a menu) leave smoothly even when whatever owns it disappears in the same
 * moment, such as a card removed by the action its own sheet just took, or a row whose menu item
 * opened another page. React would drop the layer in one frame, open or halfway through closing,
 * because its exit animation dies with its owner; instead, a copy of the layer as it last looked
 * is left in place, inert, and fades out (decision 204). A layer that finished closing normally
 * leaves an invisible copy, which goes with it. Opacity and transform only; with Reduce Motion it
 * only fades.
 *
 * @returns A ref for the layer's outermost element. React detaches it just before removing the
 *   element, which is the last moment the layer can still be copied as it looked.
 */
export function useLeaveWithOwner(): RefCallback<HTMLElement> {
  return useCallback((node: HTMLElement | null) => {
    if (!node) return;
    return () => handOff(node);
  }, []);
}
