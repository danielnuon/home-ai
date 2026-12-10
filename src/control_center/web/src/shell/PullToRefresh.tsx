/**
 * @file Pull down from the top of any screen to refresh it, as in an iPhone app (decision 238;
 * it used to open Wayfinder, which keeps its button and the "." key).
 *
 * Only on a touch screen, only when the page is already at its top, and never while typing or
 * inside an open sheet, so it never fights a scroll. A hint follows the finger down and says
 * "Release to refresh" once the pull is far enough; letting go there refetches everything on
 * screen, and the hint stays, turning, until the fresh data is in. Screen readers hear
 * "Refreshing…" from a status line; the hint itself is hidden from them.
 */
import { useQueryClient } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { m, useMotionValue, useTransform } from "../design/motion";
import { scroller } from "./scroll";

const PULL_PX = 72;

type TouchHandler = (event: TouchEvent) => void;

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

/** The hint at the top edge, and the touch listeners that drive it. */
export function PullToRefresh() {
  const client = useQueryClient();
  const pull = useMotionValue(0);
  const [ready, setReady] = useState(false);
  const [busy, setBusy] = useState(false);
  const from = useRef<number | null>(null);
  const y = useTransform(pull, [0, PULL_PX], [-40, 12]);
  const opacity = useTransform(pull, [0, PULL_PX / 2, PULL_PX], [0, 0.6, 1]);

  useEffect(() => {
    let refreshing = false;
    const reset = () => {
      from.current = null;
      setReady(false);
      if (!refreshing) pull.set(0);
    };
    const refresh = async () => {
      refreshing = true;
      setBusy(true);
      pull.set(PULL_PX);
      try {
        await client.invalidateQueries();
      } finally {
        refreshing = false;
        setBusy(false);
        pull.set(0);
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
      const distance = Math.max(0, (touch.clientY - from.current) * 0.5);
      if (scroller().scrollTop > 0) return reset();
      pull.set(Math.min(distance, PULL_PX * 1.4));
      setReady(distance >= PULL_PX);
    };
    const onEnd = () => {
      const go = from.current !== null && pull.get() >= PULL_PX;
      reset();
      if (go) void refresh();
    };
    // A cancelled touch only resets; it never refreshes.
    return listenTouches(onStart, onMove, onEnd, reset);
  }, [client, pull]);

  // The status line sits inside the fixed hint: as a child of the page column it would take the
  // column's width and widen the page.
  return (
    <m.div className="pull-hint" style={{ y, opacity }}>
      <RefreshCw size={16} className={busy ? "spin" : undefined} aria-hidden="true" />
      <span aria-hidden="true">
        {busy ? "Refreshing…" : ready ? "Release to refresh" : "Pull to refresh"}
      </span>
      <span className="visually-hidden" role="status">
        {busy ? "Refreshing…" : ""}
      </span>
    </m.div>
  );
}
