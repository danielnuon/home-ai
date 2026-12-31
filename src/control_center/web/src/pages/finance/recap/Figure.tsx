/** @file A recap card's big number, which counts up when its card comes into view. */
import { useEffect, useRef } from "react";
import { usePrefersReducedMotion } from "../../../design/motion";
import { after } from "./art";
import { useOnScreen } from "./onScreen";

const COUNT_MS = 1100;

interface FigureProps {
  value: number;
  /** How the number reads, such as dollars. */
  show: (value: number) => string;
  /** When it comes in, in seconds. */
  at?: number;
  className?: string;
}

/** The number. A screen reader gets the value itself, never a number on its way there. */
export function Figure({ value, show, at = 0, className = "" }: FigureProps) {
  const onScreen = useOnScreen();
  const reduced = usePrefersReducedMotion();
  const text = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    const element = text.current;
    if (!element || !onScreen || reduced) return;
    const began = performance.now() + at * 1000;
    let frame = requestAnimationFrame(function step(now) {
      const progress = Math.min(Math.max((now - began) / COUNT_MS, 0), 1);
      element.textContent = show(Math.round(value * (1 - (1 - progress) ** 3)));
      if (progress < 1) frame = requestAnimationFrame(step);
    });
    return () => {
      cancelAnimationFrame(frame);
      element.textContent = show(value);
    };
  }, [onScreen, reduced, value, show, at]);
  return (
    <p className={`recap-figure recap-in ${className}`} style={after(at)}>
      <span className="visually-hidden">{show(value)}</span>
      <span ref={text} aria-hidden="true">
        {show(value)}
      </span>
    </p>
  );
}
