/**
 * @file Where Back goes (spec 7.16, rule 14; decision 127). Every page opened from inside a page,
 * such as Live from Today's Live widget, remembers the page it was opened from, and a Back button
 * above it is named after that page. A page chosen in the navigation starts a new trail, so it
 * shows none. Changing a filter or opening an item on the same page stays on the same step: Back
 * still names the page before it and skips the in-page steps on the way.
 *
 * On a phone the installed app has no browser Back, so no page may be a dead end. The trail is
 * kept for the session, so it survives a reload, and a page reached with no trail (a link from
 * outside, an address opened directly) goes back to the page it belongs under.
 */
import { createContext, useContext, useEffect, type ReactNode } from "react";
import {
  matchPath,
  NavigationType,
  useLocation,
  useNavigate,
  useNavigationType,
  type Location,
} from "react-router-dom";
import { ROUTES, TAB_PATHS, type PageRoute } from "../routes";

/** The page Back returns to: its history entry, its route's name, and how many entries away. */
interface BackTarget {
  from: string;
  label: string;
  steps: number;
}

/** What a Back control needs: the name of the page it returns to, and the way there. */
export interface Back {
  label: string;
  go: () => void;
}

/** Whether a link came from the navigation itself, which starts a new trail. */
export const FROM_NAV = { fromNav: true };

const chosenInNav = (location: Location) =>
  Boolean((location.state as { fromNav?: boolean } | null)?.fromNav);

/** Addresses whose query opens a page of its own rather than a filter: path to parameter. */
const VIEW_PARAMS: Record<string, string> = {
  "/agents": "show",
  "/chat": "thread",
  "/media": "show",
};

type Place = Pick<Location, "pathname" | "search">;

/** The full view an address opens within its path, such as one of the Jobs lists, or null. */
function viewOf({ pathname, search }: Place): string | null {
  const param = VIEW_PARAMS[pathname];
  return param ? new URLSearchParams(search).get(param) : null;
}

const samePage = (a: Place, b: Place) =>
  a.pathname === b.pathname && (viewOf(a) === null) === (viewOf(b) === null);

/** The route with the longest plain path the address is at or under; Today only for itself. */
function routeAbove(pathname: string): PageRoute | undefined {
  return ROUTES.filter(
    ({ path }) => pathname === path || (path !== "/" && pathname.startsWith(`${path}/`)),
  ).sort((a, b) => b.path.length - a.path.length)[0];
}

/** Pages whose parent the address doesn't show. */
const PARENTS: Record<string, string> = { "/notes": "/areas" };

const labelOf = ({ pathname }: Place) =>
  ROUTES.find(({ path }) => matchPath(path, pathname))?.label ?? "the last page";

/** Whether a page's own title says more than its route's name: one item, or a full view. */
const hasOwnName = (place: Place) =>
  viewOf(place) !== null || !ROUTES.some(({ path }) => path === place.pathname);

/** The page an address belongs under, for one reached with no trail; null for a main page. */
export function parentOf(place: Place): { path: string; label: string } | null {
  const { pathname } = place;
  const route = ROUTES.find(({ path }) => path === pathname);
  if (route && viewOf(place) !== null) return { path: pathname, label: route.label };
  if (route) {
    return route.inNav || TAB_PATHS.includes(pathname) ? null : { path: "/", label: "Today" };
  }
  const above = routeAbove(PARENTS[`/${pathname.split("/")[1]}`] ?? pathname);
  return above ? { path: above.path, label: above.label } : null;
}

const STORE = "brain.trail";
/** How many entries are kept across a reload; older ones fall back to the page above them. */
const KEPT = 100;

/** The trail from before a reload. Only route names are kept, never a note's or person's title. */
function restored(): Map<string, BackTarget | null> {
  try {
    const kept: unknown = JSON.parse(window.sessionStorage.getItem(STORE) ?? "[]");
    return new Map(kept as [string, BackTarget][]);
  } catch {
    // No storage, or something else's data in it: start fresh.
    return new Map();
  }
}

function keep() {
  try {
    const entries = [...trail].filter(([, target]) => target !== null).slice(-KEPT);
    window.sessionStorage.setItem(STORE, JSON.stringify(entries));
  } catch {
    // Without storage the trail simply doesn't survive a reload.
  }
}

/** Each history entry's Back target, by entry key, and the entry shown last. */
const trail = restored();
const shown: { current: Location | null } = { current: null };
/** The titles of the pages shown, by entry key; in memory only. */
const titles = new Map<string, string>();

/** The Back target of an entry that was just reached, from the entry shown before it. */
function targetFor(
  location: Location,
  type: NavigationType,
  from: Location | null,
): BackTarget | null {
  if (!from || type === NavigationType.Pop) return null;
  const before = trail.get(from.key) ?? null;
  if (type === NavigationType.Replace) return before;
  if (chosenInNav(location)) return null;
  if (!samePage(from, location)) return { from: from.key, label: labelOf(from), steps: 1 };
  return before && { ...before, steps: before.steps + 1 };
}

const TrailContext = createContext<BackTarget | null>(null);

/** Works out each history entry's Back target as it is reached, and keeps it for when it returns. */
export function TrailProvider({ children }: { children: ReactNode }) {
  const location = useLocation();
  const type = useNavigationType();
  if (!trail.has(location.key)) trail.set(location.key, targetFor(location, type, shown.current));
  useEffect(() => {
    shown.current = location;
    keep();
  }, [location]);
  return (
    <TrailContext.Provider value={trail.get(location.key) ?? null}>
      {children}
    </TrailContext.Provider>
  );
}

/** Remembers the current page's title, so Back can name it from the pages opened inside it. */
export function useTrailTitle(title: string) {
  const location = useLocation();
  useEffect(() => {
    if (hasOwnName(location)) titles.set(location.key, title);
    else titles.delete(location.key);
  }, [location, title]);
}

/**
 * The way back from the current page: to the page it was opened from, else to the page it
 * belongs under. Null on a main page reached from the navigation.
 */
export function useBack(): Back | null {
  const target = useContext(TrailContext);
  const location = useLocation();
  const navigate = useNavigate();
  if (target) {
    return {
      label: titles.get(target.from) ?? target.label,
      go: () => void navigate(-target.steps),
    };
  }
  const parent = chosenInNav(location) ? null : parentOf(location);
  return parent && { label: parent.label, go: () => void navigate(parent.path, { replace: true }) };
}
