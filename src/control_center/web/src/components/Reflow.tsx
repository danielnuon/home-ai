/**
 * @file Lists that change in place (spec 7.14; decision 128). When a filter narrows or widens a
 * list, the cards that go fade and settle back, the cards that come fade in where they will sit,
 * and the cards that stay glide to their new places, instead of the whole list being swapped in
 * one frame. A view that changes wholesale, such as Threads to Boards, crossfades instead.
 *
 * Position and opacity only, so it stays on the compositor (7.17). With Reduce Motion the app's
 * MotionConfig drops the movement and keeps a plain fade.
 */
import type { ReactNode } from "react";
import { AnimatePresence, ARRIVE, EASE, ENTER, FADE, LEAVE, m, SETTLE } from "../design/motion";

/** A list whose items come, go and move smoothly. Each child must be a `ReflowItem` with a key. */
export function Reflow({ children }: { children: ReactNode }) {
  return (
    <AnimatePresence initial={false} mode="popLayout">
      {children}
    </AnimatePresence>
  );
}

/**
 * How an item of a `Reflow` moves, for an element that must stay itself (a chip, a face in a
 * row) rather than gain a wrapper: spread it onto an `m.button` or `m.span` with a key.
 */
export const REFLOW = {
  layout: "position",
  ...ENTER,
  exit: LEAVE,
  transition: { duration: 0.24, ease: EASE, layout: SETTLE },
} as const;

/** One item of a `Reflow` list. */
export function ReflowItem({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <m.div className={className ? `reflow-item ${className}` : "reflow-item"} {...REFLOW}>
      {children}
    </m.div>
  );
}

/**
 * Content that is replaced as a whole when `id` changes: the old fades out while the new rises in
 * over it, in the same place. Both share one grid cell during the crossfade, so the space never
 * collapses to nothing between them and what is below does not jump up and back down.
 */
export function Swap({
  id,
  className = "swap stack",
  inline = false,
  children,
}: {
  id: string;
  className?: string;
  /** A span rather than a block, for a part of a line such as a status or a button. */
  inline?: boolean;
  children: ReactNode;
}) {
  const Box = inline ? m.span : m.div;
  const Cell = inline ? "span" : "div";
  return (
    <Cell className={inline ? "swap-cell inline" : "swap-cell"}>
      <AnimatePresence initial={false}>
        <Box key={id} className={className} {...ARRIVE} exit={FADE}>
          {children}
        </Box>
      </AnimatePresence>
    </Cell>
  );
}

/**
 * Content shown only `when` something is true, such as an expanded card's transcript or a reason
 * field: it rises in when it opens and fades out when it closes, rather than appearing.
 */
export function Reveal({
  when,
  className,
  id,
  inline = false,
  children,
}: {
  when: boolean;
  className?: string;
  id?: string;
  /** A span rather than a block, for a part of a line such as a badge or a button. */
  inline?: boolean;
  children: ReactNode;
}) {
  const Box = inline ? m.span : m.div;
  return (
    <AnimatePresence initial={false}>
      {when && (
        <Box key="reveal" id={id} className={className} {...ARRIVE} exit={FADE}>
          {children}
        </Box>
      )}
    </AnimatePresence>
  );
}
