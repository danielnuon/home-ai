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
import {
  useCallback,
  useLayoutEffect,
  useRef,
  useSyncExternalStore,
  type RefCallback,
} from "react";

export {
  AnimatePresence,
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

function subscribe(onChange: () => void): () => void {
  const query = window.matchMedia(REDUCE);
  query.addEventListener("change", onChange);
  return () => query.removeEventListener("change", onChange);
}

/** Whether the person has asked their device for less motion. */
export function usePrefersReducedMotion(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => window.matchMedia(REDUCE).matches,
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
  const frames: Keyframe[] = window.matchMedia(REDUCE).matches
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
 * Lets an open layer (a sheet, a menu) leave smoothly even when whatever owns it disappears in
 * the same moment, such as a card removed by the action its own sheet just took. React would
 * drop the layer in one frame, because its exit animation dies with its owner; instead, a copy of
 * the layer as it last looked is left in place, inert, and fades out (decision 204). Opacity
 * and transform only; with Reduce Motion it only fades.
 *
 * @param open - Whether the layer is open now; a layer that closed normally has already faded.
 * @returns A ref for the layer's outermost element. React detaches it just before removing the
 *   element, which is the last moment the layer can still be copied as it looked.
 */
export function useLeaveWithOwner(open: boolean): RefCallback<HTMLElement> {
  const stillOpen = useRef(open);
  useLayoutEffect(() => {
    stillOpen.current = open;
  }, [open]);
  return useCallback((node: HTMLElement | null) => {
    if (!node) return;
    return () => {
      if (stillOpen.current) handOff(node);
    };
  }, []);
}
