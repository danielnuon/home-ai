/**
 * @file The three navigation layouts (spec 7.12): a full sidebar on desktop, a slim rail of icons
 * and labels on a tablet, and a bottom tab bar on a phone.
 *
 * Pressing the page you are already on works the way a phone's tab bar does (spec 7.16, rule 14):
 * from a filtered or deeper view it goes back to the page itself, from partway down it glides to
 * the top, and at the top it refreshes what the page shows.
 *
 * The page you are on is marked three ways, so it never rests on colour alone: a tinted pill sits
 * behind it, its icon draws heavier in the accent colour, and its label turns bold. The pill glides
 * from the old page to the new one (a shared layout move, transform only); with Reduce Motion it
 * simply appears in its new place.
 */
import { useFlag } from "../components/BuildGate";
import { useQueryClient } from "@tanstack/react-query";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { ChevronRight } from "lucide-react";
import { useRef } from "react";
import { usePlatform, useToday } from "../api/queries";
import type { StatusLabel } from "../api/types";
import { inNavigation, ROUTES, TAB_PATHS, type PageRoute } from "../routes";
import { useToast } from "../components/Toasts";
import { AnimatePresence, EASE, FADE, m } from "../design/motion";
import { scroller, scrollToTop, useStepBack } from "./scroll";
import { StopControl } from "./StopControl";
import { FROM_NAV } from "./trail";

/** A small count or mark beside a navigation label. */
function Badge({ value }: { value: StatusLabel | undefined }) {
  if (!value) return null;
  return <span className={`nav-badge status-${value.status}`}>{value.label}</span>;
}

/** What pressing the current page's own link does: back to the page, then to its top, then refresh. */
function useReselect(path: string) {
  const location = useLocation();
  const navigate = useNavigate();
  const client = useQueryClient();
  const toast = useToast();
  return (event: React.MouseEvent) => {
    if (location.pathname !== path) return;
    event.preventDefault();
    if (location.search) navigate(path, { state: FROM_NAV });
    else if (scroller().scrollTop > 0) scrollToTop();
    else {
      void client.invalidateQueries();
      toast({ message: "Refreshed" });
    }
  };
}

interface NavItemProps {
  page: PageRoute;
  badges: Record<string, StatusLabel>;
  /** Which bar the item is in; the active pill glides only within its own bar. */
  bar: "sidebar" | "tabs";
  /** Also marks the item as the current one on these addresses (More, for the pages it lists). */
  alsoActive?: (pathname: string) => boolean;
}

/** One navigation link with its icon, label and badge, and the pill when it is the current page. */
function NavItem({ page, badges, bar, alsoActive }: NavItemProps) {
  const Icon = page.icon;
  const reselect = useReselect(page.path);
  const { pathname } = useLocation();
  const elsewhere = alsoActive?.(pathname) ?? false;
  const flag = useFlag(page.path);
  return (
    <NavLink
      to={page.path}
      state={FROM_NAV}
      end={page.path === "/"}
      className={({ isActive }) => (isActive || elsewhere ? "nav-item active" : "nav-item")}
      onClick={reselect}
    >
      {({ isActive: here }) => {
        const isActive = here || elsewhere;
        return (
          <>
            {isActive && (
              <m.span
                layoutId={`nav-pill-${bar}`}
                className="nav-pill"
                data-motion="glide"
                aria-hidden="true"
                transition={{ type: "spring", stiffness: 420, damping: 38 }}
              />
            )}
            <span className="nav-icon">
              <Icon
                size={bar === "tabs" ? 20 : 18}
                strokeWidth={isActive ? 2.5 : 2}
                aria-hidden="true"
              />
            </span>
            <span className="nav-label">{page.label}</span>
            <Badge value={page.badge ? badges[page.badge] : undefined} />
            {flag?.status === "not_built" && (
              <span className="nav-soon" title={`Not built yet · ${flag.phase}`}>
                Soon
              </span>
            )}
          </>
        );
      }}
    </NavLink>
  );
}

function useBadges(): Record<string, StatusLabel> {
  return (usePlatform().data?.badges ?? {}) as Record<string, StatusLabel>;
}

/** The pages in the navigation now: optional pages show only while their feature is on. */
export function useNavRoutes(): PageRoute[] {
  const featuresOn = usePlatform().data?.features_on ?? [];
  return ROUTES.filter((page) => inNavigation(page, featuresOn));
}

/** The desktop sidebar, or the tablet rail when `rail` is set. */
export function Sidebar({ rail = false }: { rail?: boolean }) {
  const badges = useBadges();
  const pages = useNavRoutes();
  return (
    <nav className={rail ? "rail" : "sidebar"} aria-label="Main">
      <span className="brand">Brain</span>
      <div className="nav-items">
        {pages.map((page) => (
          <NavItem key={page.path} page={page} badges={badges} bar="sidebar" />
        ))}
      </div>
      <StopControl compact={rail} />
    </nav>
  );
}

/** The page tab an address belongs to, or More for every page More lists. */
const tabFor = (pathname: string) =>
  TAB_PATHS.filter((path) => path !== "/more").find((path) =>
    path === "/" ? pathname === "/" : pathname === path || pathname.startsWith(`${path}/`),
  ) ?? "/more";

/** Whether an address belongs to one of the four page tabs, rather than to More. */
const underTab = (pathname: string) => tabFor(pathname) !== "/more";

/** How the strip comes and goes as a page shows or leaves it: the app's fade in and out (7.14). */
const STRIP_FADE = {
  initial: { opacity: 0 },
  animate: { opacity: 1 },
  exit: FADE,
  transition: { duration: 0.24, ease: EASE },
} as const;

interface WorkCount {
  mark: string;
  count: number;
  words: string;
  status: string;
}

/** The live work counts the phone's status strip shows, worded and marked as on Today's chips. */
function useWorkCounts(): WorkCount[] {
  const today = useToday().data;
  if (!today) return [];
  const running = today.tasks.filter((task) => task.session_state === "running").length;
  const counts: WorkCount[] = [
    { mark: "◐", count: running, words: "working", status: "in_progress" },
    { mark: "■", count: today.blocked_threads, words: "blocked", status: "problem" },
    { mark: "●", count: today.review_ready_threads, words: "to review", status: "healthy" },
  ];
  return counts.filter((part) => part.count > 0);
}

/** Pages where the strip would repeat what is on screen or crowd the message box. */
const STRIP_HIDDEN = ["/work", "/chat"];

/**
 * The status strip (decision 205): one line of live work above the bar, opening Work. When the bar
 * steps back it slides down into the bar's row, between the current tab and Wayfinder.
 */
function StatusStrip({ back }: { back: boolean }) {
  const parts = useWorkCounts();
  const { pathname } = useLocation();
  const hidden = STRIP_HIDDEN.some((path) => pathname === path || pathname.startsWith(`${path}/`));
  const show = parts.length > 0 && !hidden;
  return (
    <AnimatePresence initial={false}>
      {show && (
        <m.div key="strip" className="tab-strip" data-back={back || undefined} {...STRIP_FADE}>
          <Link to="/work" state={FROM_NAV} className="tab-strip-link">
            {/* Both wordings are always drawn, one over the other, and crossfade as the bar steps
                back, so the line never changes in a single frame. */}
            <span className="tab-strip-text" aria-hidden="true">
              <span className="tab-strip-full">
                {parts.map((part, index) => (
                  <span key={part.status} className={`status-${part.status}`}>
                    {index > 0 && <span className="muted"> · </span>}
                    {part.mark} {part.count} {part.words}
                  </span>
                ))}
              </span>
              <span className="tab-strip-short">
                {parts.map((part, index) => (
                  <span key={part.status} className={`status-${part.status}`}>
                    {index > 0 && <span className="muted"> · </span>}
                    {part.mark} {part.count}
                  </span>
                ))}
              </span>
            </span>
            <ChevronRight size={16} className="muted" aria-hidden="true" />
            <span className="visually-hidden">
              {parts.map((part) => `${part.count} ${part.words}`).join(", ")}, open Work
            </span>
          </Link>
        </m.div>
      )}
    </AnimatePresence>
  );
}

/**
 * The bar's contents: the row of tabs, and over its start the current tab alone. Both are always
 * drawn and crossfade as the bar steps back, so the pill keeps its place and nothing is rebuilt
 * mid-motion; the island's narrowing is a CSS transition on the bar itself (shell.css).
 */
function BarContents({ bringBack }: { bringBack: () => void }) {
  const badges = useBadges();
  const tabs = ROUTES.filter((page) => TAB_PATHS.includes(page.path));
  const { pathname } = useLocation();
  const current = tabs.find((page) => page.path === tabFor(pathname));
  const CurrentIcon = current?.icon;
  const row = useRef<HTMLDivElement>(null);
  return (
    <>
      <div className="tab-row" ref={row}>
        {tabs.map((page) => (
          <NavItem
            key={page.path}
            page={page}
            badges={badges}
            bar="tabs"
            alsoActive={page.path === "/more" ? (path) => !underTab(path) : undefined}
          />
        ))}
      </div>
      {current && CurrentIcon && (
        <button
          type="button"
          className="tab-current"
          aria-label={`${current.label}, show all tabs`}
          onClick={() => {
            bringBack();
            // The button fades away under the returning tabs; the current tab takes the focus.
            requestAnimationFrame(() =>
              row.current?.querySelector<HTMLElement>(".active")?.focus(),
            );
          }}
        >
          <CurrentIcon size={20} strokeWidth={2.5} aria-hidden="true" />
        </button>
      )}
    </>
  );
}

/**
 * The phone's bottom bar (decision 205): a floating island with Today, Work, Chat, Directory and
 * More, the Wayfinder button beside it in the same row, and the status strip above. More stays
 * marked on every page it lists, so the bar always says where you are.
 *
 * While the Owner scrolls down a page the bar steps back to just the current tab, and the strip
 * slides into the row; scrolling up, reaching the top or the end, or tapping the tab brings every
 * tab back. While stepped back the hidden row is out of the focus order and the accessibility tree
 * (visibility, after its fade), and the current tab is the bar's one button.
 */
export function TabBar() {
  const [back, bringBack] = useStepBack();
  return (
    <>
      <div className="tab-shade" aria-hidden="true" />
      <StatusStrip back={back} />
      <nav className="tab-bar" data-back={back || undefined} aria-label="Main">
        <BarContents bringBack={bringBack} />
      </nav>
    </>
  );
}
