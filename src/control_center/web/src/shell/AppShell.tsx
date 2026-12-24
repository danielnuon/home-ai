/**
 * @file The frame around every page: navigation for the current layout, global banners, the
 * search field with the help button, the floating Wayfinder button, the pull-down to refresh, the
 * ambient background, and the page itself.
 */
import { Search } from "lucide-react";
import { Suspense, useEffect, useRef, useState, type FormEvent } from "react";
import { Outlet, useLocation, useNavigate } from "react-router-dom";
import { Ambient } from "../design/Ambient";
import { ARRIVE, m } from "../design/motion";
import { startScrollLight } from "../design/light";
import { useLayout } from "../design/useLayout";
import { BackButton } from "./BackButton";
import { Banners } from "./Banners";
import { GuideProvider, WayfinderButton } from "./Guide";
import { HelpMenu } from "./Help";
import { startKeyboardWatch } from "./keyboard";
import { Sidebar, TabBar } from "./Navigation";
import { PullToRefresh } from "./PullToRefresh";
import { useScrollMemory } from "./scroll";
import { TrailProvider } from "./trail";

/** "Search or ask Wayfinder": opens Search with the words typed. */
function SearchField() {
  const navigate = useNavigate();
  const [text, setText] = useState("");
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (text.trim()) navigate(`/search?q=${encodeURIComponent(text.trim())}`);
  };
  return (
    <form role="search" className="search-field" onSubmit={submit}>
      <Search size={16} className="muted" aria-hidden="true" />
      <input
        className="grow"
        type="search"
        aria-label="Search or ask Wayfinder"
        placeholder="Search or ask Wayfinder"
        value={text}
        onChange={(event) => setText(event.target.value)}
      />
    </form>
  );
}

/**
 * Each page rises in when you arrive (spec 7.14, "nothing pops in"). Keyed by the path only, so a
 * filter or a chosen lead in the query string updates in place rather than replaying it. Opacity
 * and transform only, so it never costs a layout per frame.
 */
function PageArrival() {
  const { pathname } = useLocation();
  return (
    <m.div key={pathname} className="page-arrival" {...ARRIVE}>
      <BackButton />
      <Outlet />
    </m.div>
  );
}

/** The app frame for the current layout. */
export function AppShell() {
  const layout = useLayout();
  const page = useRef<HTMLElement>(null);
  useScrollMemory();
  useEffect(startScrollLight, []);
  useEffect(startKeyboardWatch, []);
  return (
    <GuideProvider>
      <div className={`shell shell-${layout}`}>
        <Ambient />
        {layout === "desktop" && <Sidebar />}
        {layout === "tablet" && <Sidebar rail />}
        {layout !== "desktop" && <PullToRefresh target={page} />}
        <main className="content" ref={page}>
          <Banners />
          <div className="top-bar">
            <SearchField />
            <HelpMenu />
          </div>
          <Suspense fallback={<div className="loading" aria-busy="true" />}>
            <TrailProvider>
              <PageArrival />
            </TrailProvider>
          </Suspense>
        </main>
        <WayfinderButton />
        {layout === "phone" && <TabBar />}
      </div>
    </GuideProvider>
  );
}
