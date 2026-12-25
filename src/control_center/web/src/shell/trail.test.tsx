/**
 * @file Back names the page you came from, skips in-page steps, and is absent after the navigation.
 */
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { Link, MemoryRouter, Outlet, Route, Routes, useNavigate } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { Page } from "../components/Page";
import { BackButton } from "./BackButton";
import { FROM_NAV, parentOf, TrailProvider } from "./trail";

/** Live with a filter that adds a history entry, as the real page does. */
function Live() {
  const navigate = useNavigate();
  return (
    <Page title="Live">
      <button type="button" onClick={() => navigate("/live?show=running")}>
        Running
      </button>
    </Page>
  );
}

function app(at = "/") {
  render(
    <MemoryRouter initialEntries={[at]}>
      <Routes>
        <Route
          element={
            <TrailProvider>
              <Link to="/live" state={FROM_NAV}>
                Nav Live
              </Link>
              <BackButton />
              <Outlet />
            </TrailProvider>
          }
        >
          <Route
            path="/"
            element={
              <Page title="Today">
                <Link to="/live">Live widget</Link>
              </Page>
            }
          />
          <Route path="/live" element={<Live />} />
          <Route
            path="/areas/home"
            element={
              <Page title="Home upkeep">
                <Link to="/notes/internal/gutters.md">Gutters</Link>
              </Page>
            }
          />
          <Route path="/notes/internal/gutters.md" element={<p>Loading</p>} />
          <Route path="/areas" element={<Page title="Areas">All areas</Page>} />
          <Route
            path="/agents"
            element={
              <Page title="Jobs">
                <Link to="/agents?show=failed">Failed jobs</Link>
                <Link replace to="/agents?show=next">
                  Next filter
                </Link>
              </Page>
            }
          />
        </Route>
      </Routes>
    </MemoryRouter>,
  );
}

describe("Back", () => {
  it("returns to the page a widget was opened from, past in-page steps", () => {
    app();
    expect(screen.queryByRole("button", { name: /back to/i })).toBeNull();
    fireEvent.click(screen.getByRole("link", { name: "Live widget" }));
    fireEvent.click(screen.getByRole("button", { name: "Running" }));
    fireEvent.click(screen.getByRole("button", { name: "Back to Today" }));
    expect(screen.getByRole("heading", { name: "Today" })).toBeInTheDocument();
  });

  it("is absent on a page chosen in the navigation", () => {
    app();
    fireEvent.click(screen.getByRole("link", { name: "Nav Live" }));
    expect(screen.getByRole("heading", { name: "Live" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /back to/i })).toBeNull();
  });

  it("names one opened item by its title, and shows before the next page has loaded", () => {
    app("/areas/home");
    fireEvent.click(screen.getByRole("link", { name: "Gutters" }));
    expect(screen.getByText("Loading")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Back to Home upkeep" }));
    expect(screen.getByRole("heading", { name: "Home upkeep" })).toBeInTheDocument();
  });

  it("goes to the page above when there is no page before it", () => {
    app("/areas/home");
    fireEvent.click(screen.getByRole("button", { name: "Back to Areas" }));
    expect(screen.getByRole("heading", { name: "Areas" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /back to/i })).toBeNull();
  });

  it("leaves a full Jobs list for Jobs in one step, whatever filter was tried", () => {
    app("/agents");
    expect(screen.queryByRole("button", { name: /back to/i })).toBeNull();
    fireEvent.click(screen.getByRole("link", { name: "Failed jobs" }));
    fireEvent.click(screen.getByRole("link", { name: "Next filter" }));
    fireEvent.click(screen.getByRole("button", { name: "Back to Jobs" }));
    expect(screen.queryByRole("button", { name: /back to/i })).toBeNull();
  });

  it("keeps the trail across a reload, without keeping any title", async () => {
    app("/areas/home");
    fireEvent.click(screen.getByRole("link", { name: "Gutters" }));
    const kept = window.sessionStorage.getItem("brain.trail") ?? "";
    expect(kept).toContain('"label":"Area"');
    expect(kept).not.toContain("Home upkeep");
    // A reload: the modules start again, and the router hands back the same entry key.
    const [key] = (JSON.parse(kept) as [string, unknown][]).at(-1) ?? [""];
    vi.resetModules();
    cleanup();
    const fresh = await import("./trail");
    const { BackButton: FreshBack } = await import("./BackButton");
    const router = await import("react-router-dom");
    render(
      <router.MemoryRouter
        initialEntries={["/areas/home", { pathname: "/notes/internal/gutters.md", key }]}
      >
        <fresh.TrailProvider>
          <FreshBack />
        </fresh.TrailProvider>
      </router.MemoryRouter>,
    );
    expect(screen.getByRole("button", { name: "Back to Area" })).toBeInTheDocument();
  });
});

describe("the page above", () => {
  it.each([
    ["/notes/internal/a.md", "", "/areas"],
    ["/work/items/7", "", "/work"],
    ["/services/engine", "", "/services"],
    ["/idea-chats/3", "", "/idea-chats"],
    ["/agents", "?show=failed", "/agents"],
    ["/chat", "?lead=atlas&thread=TH-0216", "/chat"],
    ["/live", "", "/"],
    ["/trash", "", "/"],
  ])("of %s%s is %s", (pathname, search, above) => {
    expect(parentOf({ pathname, search })?.path).toBe(above);
  });

  it.each(["/", "/more", "/backups", "/agents", "/nowhere"])("of %s is none", (pathname) => {
    expect(parentOf({ pathname, search: "" })).toBeNull();
  });
});
