/**
 * @file A filter that picks one value from a short list: a pill that names what is shown, and
 * the shared menu with every choice (spec 7.15, pattern catalog; 7.16, rule 13).
 *
 * The pill reads "Pipeline: All" or "Pipeline: Development", so the current filter is always on
 * screen. It opens the same menu as "…", by press, right-click or long press, and the chosen value
 * carries a check. Pages keep the value in the URL so a link opens the same view.
 *
 * Every page puts its filters in one `FilterBar` (decision 203): a single line of pills that
 * scrolls sideways on a phone rather than wrapping into rows, with Clear once anything narrows,
 * so the content the filters act on stays near the top of the screen.
 */
import { Check, ChevronDown, X } from "lucide-react";
import type { ReactNode } from "react";
import { AnimatePresence, ENTER, LEAVE, m } from "../design/motion";
import { useMoreMenu } from "./MoreMenu";

/** The value a filter takes when it shows everything. */
export const ALL = "all";

interface FilterMenuProps {
  label: string;
  value: string;
  /** Each choice after All, as [value, words]. */
  options: readonly (readonly [string, string])[];
  onChange: (value: string) => void;
}

/**
 * One filter pill and its menu.
 *
 * @param props - The filter's name, its value, its choices and what to do on a change.
 * @returns The pill, with its menu.
 */
export function FilterMenu({ label, value, options, onChange }: FilterMenuProps) {
  const choices: (readonly [string, string])[] = [[ALL, "All"], ...options];
  const current = choices.find(([option]) => option === value)?.[1] ?? "All";
  const { button, menu } = useMoreMenu(
    choices.map(([option, words]) => ({
      label: words,
      icon: option === value ? Check : undefined,
      onSelect: () => onChange(option),
    })),
    label,
    {
      icon: ChevronDown,
      name: `${label}: ${current}`,
      text: `${label}: ${current}`,
      active: value !== ALL,
    },
  );
  return (
    <>
      {button}
      {menu}
    </>
  );
}

/**
 * The one line of filters a page has: its pills, then Clear while any filter narrows the view.
 *
 * @param props - The pills, and what Clear does; with no `onClear`, Clear is not shown.
 * @returns The bar.
 */
export function FilterBar({ children, onClear }: { children: ReactNode; onClear?: () => void }) {
  return (
    <div className="filter-bar" role="group" aria-label="Filters">
      {children}
      <AnimatePresence initial={false}>
        {onClear && (
          <m.button
            key="clear"
            type="button"
            className="btn compact ghost filter-clear"
            onClick={onClear}
            {...ENTER}
            exit={LEAVE}
            transition={{ duration: 0.2 }}
          >
            <X size={16} aria-hidden="true" />
            Clear
          </m.button>
        )}
      </AnimatePresence>
    </div>
  );
}
