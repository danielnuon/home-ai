/**
 * @file What shows when a page can't open or breaks, in place of the router's developer screen.
 *
 * A page whose code did not load is reloaded by itself when that is safe (see `pageLoad.ts`).
 * Anything else, and a page that breaks while running, gets a plain message with a way on.
 */
import { useCallback, useEffect, useState } from "react";
import { Link, useLocation, useRouteError } from "react-router-dom";
import { Page } from "../components/Page";
import { PageLoadError, recover, type Stuck } from "./pageLoad";

const MESSAGES: Record<Stuck | "broke", string> = {
  unreachable: "Brain can't be reached right now. Check your connection, then try again.",
  typed:
    "This page needs a reload to open. Reloading clears what you've typed, so copy it first if you need it.",
  failed: "This page still didn't open after a reload. Your other pages should work.",
  broke: "Something went wrong on this page. Try again, or open another page.",
};

/** The error element of every route. */
export function PageError() {
  const loadFailed = useRouteError() instanceof PageLoadError;
  const { pathname } = useLocation();
  const [problem, setProblem] = useState<Stuck | "broke" | null>(loadFailed ? null : "broke");
  const attempt = useCallback(async (asked: boolean) => {
    setProblem(null);
    setProblem(await recover(asked));
  }, []);

  useEffect(() => {
    if (!loadFailed) return undefined;
    void recover(false).then(setProblem);
    const online = () => void attempt(false);
    window.addEventListener("online", online);
    return () => window.removeEventListener("online", online);
  }, [loadFailed, attempt]);

  if (!problem) return <div className="loading" aria-busy="true" />;
  return (
    <Page title="This page didn't open">
      <div className="card empty stack" role="alert" style={{ justifyItems: "center" }}>
        <p>{MESSAGES[problem]}</p>
        <button type="button" className="btn primary" onClick={() => void attempt(true)}>
          {problem === "typed" ? "Reload" : "Try again"}
        </button>
        {pathname !== "/" && (
          <Link to="/" className="btn">
            Go to Today
          </Link>
        )}
      </div>
    </Page>
  );
}
