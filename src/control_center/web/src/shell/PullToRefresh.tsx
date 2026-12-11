/**
 * @file Pull down from the top of any screen to refresh it, as in an iPhone app (decision 245;
 * it opened Wayfinder before decision 244, and Wayfinder keeps its button and the "." key).
 *
 * The page itself follows the finger, with the rubber-band resistance of iOS, and a ring in the
 * gap it opens draws itself as the pull grows; once it closes, letting go refreshes. The page
 * then rests just below the ring, which turns until the fresh data is in, and springs back. The
 * browser's own bounce at the top is off on these screens (patterns.css), so the two never fight.
 *
 * Only on a touch screen, only when the page is already at its top, and never while typing or
 * inside an open sheet. The tab bar and Wayfinder are outside the page and stay put. With Reduce
 * Motion the page does not move; the ring only fades in and turns. Screen readers hear
 * "Refreshing…" from a status line.
 */
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type RefObject } from "react";
import {
  SETTLE,
  animate,
  m,
  useMotionValue,
  usePrefersReducedMotion,
  useTransform,
} from "../design/motion";
import { scroller } from "./scroll";

/** How far the page must come down before letting go refreshes. */
const READY_PX = 64;
/** Where the page rests while refreshing: just below the ring. */
const HOLD_PX = 52;
/** How far the page can come down at most. */
const MAX_PX = 128;

/** The rubber band: the page follows the finger less the further it goes, never past MAX_PX. */
export function resist(finger: number): number {
  if (finger <= 0) return 0;
  return MAX_PX * (1 - Math.exp(-finger / (MAX_PX * 1.5)));
}

type TouchHandler = (event: TouchEvent) => void;
type MotionNumber = ReturnType<typeof useMotionValue<number>>;

/** Listens for the pull on the window; returns the function that stops listening. */
function listenTouches(
  start: TouchHandler,
  move: TouchHandler,
  end: () => void,
  cancel: () => void,
) {
  window.addEventListener("touchstart", start, { passive: true });
  window.addEventListener("touchmove", move, { passive: true });
  window.addEventListener("touchend", end);
  window.addEventListener("touchcancel", cancel);
  return () => {
    window.removeEventListener("touchstart", start);
    window.removeEventListener("touchmove", move);
    window.removeEventListener("touchend", end);
    window.removeEventListener("touchcancel", cancel);
  };
}

/** Whether a touch starting here may begin a pull: not while typing, not inside a sheet. */
function mayPull(event: TouchEvent): boolean {
  if (document.documentElement.hasAttribute("data-keyboard")) return false;
  const target = event.target;
  return !(target instanceof Element && target.closest('[role="dialog"]'));
}

/** The ring: its arc grows with the pull, then it turns while the page refreshes. */
function Ring({ pull, busy }: { pull: MotionNumber; busy: boolean }) {
  const arc = useTransform(pull, [8, READY_PX], [0, 0.8]);
  const opacity = useTransform(pull, [0, 24], [0, 1]);
  const scale = useTransform(pull, [0, READY_PX], [0.7, 1]);
  const y = useTransform(pull, (value) => value / 2 - 14);
  return (
    <m.div className="ptr-ring" style={{ opacity, scale, y }} aria-hidden="true">
      <svg viewBox="0 0 28 28" className={busy ? "ptr-spin" : undefined}>
        <circle cx="14" cy="14" r="10" className="ptr-track" />
        <m.circle cx="14" cy="14" r="10" className="ptr-arc" style={{ pathLength: arc }} />
      </svg>
    </m.div>
  );
}

/**
 * Moves the page with the pull. At rest it carries no transform, so fixed children such as the
 * message box stay fixed to the screen.
 */
function useFollow(pull: MotionNumber, target: RefObject<HTMLElement | null>, still: boolean) {
  useEffect(
    () =>
      pull.on("change", (value) => {
        const page = target.current;
        if (page) page.style.transform = value > 0 && !still ? `translateY(${value}px)` : "";
      }),
    [pull, target, still],
  );
}

/** Pull to refresh for the page in `target` (the app's `main`). */
export function PullToRefresh({ target }: { target: RefObject<HTMLElement | null> }) {
  const client = useQueryClient();
  const still = usePrefersReducedMotion();
  const pull = useMotionValue(0);
  const [busy, setBusy] = useState(false);
  const from = useRef<number | null>(null);

  useFollow(pull, target, still);

  useEffect(() => {
    let refreshing = false;
    const settle = (to: number) => animate(pull, to, still ? { duration: 0 } : SETTLE);
    const refresh = async () => {
      refreshing = true;
      setBusy(true);
      await settle(HOLD_PX);
      try {
        await client.invalidateQueries();
      } finally {
        refreshing = false;
        setBusy(false);
        void settle(0);
      }
    };
    const onStart = (event: TouchEvent) => {
      const touch = event.touches[0];
      const atTop = scroller().scrollTop <= 0 && event.touches.length === 1;
      from.current = touch && !refreshing && atTop && mayPull(event) ? touch.clientY : null;
    };
    const onMove = (event: TouchEvent) => {
      const touch = event.touches[0];
      if (from.current === null || !touch) return;
      if (scroller().scrollTop > 0) {
        from.current = null;
        void settle(0);
        return;
      }
      pull.set(resist(touch.clientY - from.current));
    };
    const onEnd = () => {
      if (from.current === null) return;
      from.current = null;
      if (pull.get() >= READY_PX) void refresh();
      else void settle(0);
    };
    const onCancel = () => {
      from.current = null;
      if (!refreshing) void settle(0);
    };
    return listenTouches(onStart, onMove, onEnd, onCancel);
  }, [client, pull, still]);

  return (
    <>
      <Ring pull={pull} busy={busy} />
      <span className="visually-hidden" role="status">
        {busy ? "Refreshing…" : ""}
      </span>
    </>
  );
}
