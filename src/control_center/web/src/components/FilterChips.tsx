/**
 * @file Filter chips kept in the address, so Back returns to the same filtered view (spec 7.16,
 * rule 14) and a filtered link can be shared.
 *
 * Each group is one pill ("Domain: All") in a single line, never a row of chips per group, so
 * the filters take one line however many there are (decision 203). A group with fewer than two
 * values to choose from is left out, since it could filter nothing.
 */
import { useSearchParams } from "react-router-dom";
import { ALL, FilterBar, FilterMenu } from "./FilterMenu";

/** One filter: its name, the address key, and the values to choose from. */
export interface FilterGroup {
  key: string;
  label: string;
  options: { value: string; label: string }[];
}

/** The chosen value of each group, read from the address. */
export function useFilters(keys: string[]): Record<string, string | null> {
  const [params] = useSearchParams();
  return Object.fromEntries(keys.map((key) => [key, params.get(key)]));
}

/**
 * The groups as filter pills in one line (decision 203), each opening a menu of its values, with
 * Clear while any group is narrowed. Choosing a value updates the address in place.
 */
export function FilterChips({ groups }: { groups: FilterGroup[] }) {
  const [params, setParams] = useSearchParams();
  const shown = groups.filter((group) => group.options.length > 1);
  if (shown.length === 0) return null;
  const choose = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value === ALL) next.delete(key);
    else next.set(key, value);
    setParams(next, { replace: true });
  };
  const clear = () => {
    const next = new URLSearchParams(params);
    shown.forEach((group) => next.delete(group.key));
    setParams(next, { replace: true });
  };
  const narrowed = shown.some((group) => params.get(group.key) !== null);
  return (
    <FilterBar onClear={narrowed ? clear : undefined}>
      {shown.map((group) => (
        <FilterMenu
          key={group.key}
          label={group.label}
          value={params.get(group.key) ?? ALL}
          options={group.options.map((option) => [option.value, option.label] as const)}
          onChange={(value) => choose(group.key, value)}
        />
      ))}
    </FilterBar>
  );
}

/** The distinct values of `pick` across `items`, in first-seen order, as chip options. */
export function optionsOf<Item>(
  items: Item[],
  pick: (item: Item) => string | null | undefined,
  label: (value: string) => string = (value) => value,
) {
  const values = [...new Set(items.map(pick).filter((v): v is string => Boolean(v)))];
  return values.map((value) => ({ value, label: label(value) }));
}
