/**
 * @file The clock of a recap story: it fills the current card's bar and then asks for the next
 * card. It stands still while something holds it, while the page is hidden, and from the start
 * for people who asked their device for less motion.
 */
import { useEffect, useRef, type RefObject } from "react";

/** How long a card stays before the next one. */
const CARD_MS = 7500;

interface PlayProps {
  /** The current card's index; a new one starts the bar again. */
  at: number;
  playing: boolean;
  bar: RefObject<HTMLElement | null>;
  onDone: () => void;
}

/** Runs the clock; the bar's width is written straight to the element, not through React. */
export function usePlay({ at, playing, bar, onDone }: PlayProps) {
  const spent = useRef(0);
  const done = useRef(onDone);
  useEffect(() => {
    done.current = onDone;
  }, [onDone]);
  useEffect(() => {
    spent.current = 0;
  }, [at]);
  useEffect(() => {
    if (!playing) return;
    let last = performance.now();
    let frame = requestAnimationFrame(function step(now) {
      // A long gap is a hidden page or a busy phone, not time the card was seen.
      spent.current += Math.min(Math.max(now - last, 0), 100);
      last = now;
      bar.current?.style.setProperty("--played", String(Math.min(spent.current / CARD_MS, 1)));
      if (spent.current < CARD_MS) frame = requestAnimationFrame(step);
      else done.current();
    });
    return () => cancelAnimationFrame(frame);
  }, [at, playing, bar]);
}
