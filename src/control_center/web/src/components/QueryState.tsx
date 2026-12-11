/**
 * @file Loading and error states for a page's data (spec 7.16, rule 9: no dead ends).
 *
 * A page passes its query and a render function; while loading it shows a quiet placeholder, on
 * failure it says what went wrong and offers Try again, and otherwise renders the data.
 */
import type { UseQueryResult } from "@tanstack/react-query";
import { useEffect, useState, type ReactNode } from "react";
import { ApiError } from "../api/client";
import { Swap } from "./Reflow";

interface QueryStateProps<Data> {
  query: UseQueryResult<Data>;
  children: (data: Data) => ReactNode;
}

/**
 * Renders `children(data)` once the query has data. The placeholder, an error and the data
 * crossfade into one another rather than replacing each other in one frame (decision 128).
 */
export function QueryState<Data>({ query, children }: QueryStateProps<Data>) {
  const state = query.data !== undefined ? "data" : query.isError ? "error" : "loading";
  const slow = useSlow(state === "loading");
  return (
    <Swap id={state === "loading" && !slow ? "waiting" : state} className="swap stack">
      {state === "loading" && !slow ? null : <QueryBody query={query}>{children}</QueryBody>}
    </Swap>
  );
}

/** A load that answers within this time arrives as the data alone, with no placeholder before it. */
const PLACEHOLDER_AFTER_MS = 200;

/**
 * Whether loading has gone on long enough to show the placeholder. A quick answer otherwise
 * fades the placeholder in and straight back out, which reads as a flicker (decision 204).
 */
function useSlow(loading: boolean): boolean {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    if (!loading) return;
    const timer = setTimeout(() => setSlow(true), PLACEHOLDER_AFTER_MS);
    return () => {
      clearTimeout(timer);
      setSlow(false);
    };
  }, [loading]);
  return slow;
}

/** The placeholder, the error with Try again, or the data. */
function QueryBody<Data>({ query, children }: QueryStateProps<Data>) {
  if (query.data !== undefined) return <>{children(query.data)}</>;
  if (query.error instanceof ApiError && query.error.code === "not_built") {
    // A held part of a partly built page (decision 250): say so, with nothing to retry.
    return (
      <p className="muted small not-built" role="status">
        Not built yet. {query.error.reason}
      </p>
    );
  }
  if (query.isError) {
    const reason = query.error instanceof ApiError ? query.error.reason : "Brain didn't answer.";
    return (
      <div className="card stack" role="alert">
        <p className="status-problem">■ {reason}</p>
        <button type="button" className="btn" onClick={() => void query.refetch()}>
          Try again
        </button>
      </div>
    );
  }
  return (
    <div className="loading" aria-busy="true">
      <span className="visually-hidden">Loading</span>
      <div className="placeholder" />
      <div className="placeholder" />
    </div>
  );
}
