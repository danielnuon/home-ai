/**
 * @file Status words: color plus shape plus a word, everywhere (spec 7.12, "Status").
 */
import type { Status, StatusLabel } from "../api/types";
import { AnimatePresence, ARRIVE, FADE, m } from "./motion";

/** The shape that goes with each status, so status never depends on color alone. */
const STATUS_SYMBOL: Record<Status, string> = {
  healthy: "●",
  in_progress: "◐",
  attention: "▲",
  problem: "■",
  neutral: "",
};

/**
 * A status symbol and its words, in the status's text color. A new status crossfades in over the
 * old one rather than replacing it in one frame (decision 128).
 */
export function StatusText({ value, className = "" }: { value: StatusLabel; className?: string }) {
  const symbol = STATUS_SYMBOL[value.status];
  return (
    <span className="swap-cell inline">
      <AnimatePresence initial={false}>
        <m.span
          key={`${value.status}:${value.label}`}
          className={`status-${value.status} ${className}`}
          {...ARRIVE}
          exit={FADE}
        >
          {symbol && <span aria-hidden="true">{symbol} </span>}
          {value.label}
        </m.span>
      </AnimatePresence>
    </span>
  );
}
