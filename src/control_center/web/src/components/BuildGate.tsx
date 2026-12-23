/**
 * @file What the installed Brain shows for a page that is not built yet (decision 222).
 *
 * The installed Brain carries no mock data. A page whose backend is not built shows this panel,
 * saying when it arrives (or that spec v2 dropped it) and what works today; a partly built page opens with a note
 * on what is still a stand-in. With mock data (development and the preview) every page is built.
 */
import { Construction } from "lucide-react";
import type { ReactNode } from "react";
import { useBuild } from "../api/queries";
import type { AreaStatus } from "../api/types";
import { Page, Section } from "./Page";
import { RowList } from "./Rows";

/** The area a route belongs to: its own entry, else the closest parent (`/personal/:domain`). */
export function areaFor(path: string, areas: readonly AreaStatus[]): AreaStatus | undefined {
  if (path === "/") return areas.find((a) => a.path === "/");
  return areas
    .filter((a) => a.path !== "/" && (path === a.path || path.startsWith(`${a.path}/`)))
    .sort((a, b) => b.path.length - a.path.length)[0];
}

/** The area for `path` when it is flagged on the installed Brain; undefined when built. */
export function useFlag(path: string): AreaStatus | undefined {
  const build = useBuild().data;
  if (!build?.live) return undefined;
  const area = areaFor(path, build.areas);
  return area && area.status !== "built" ? area : undefined;
}

/** Whether another page may link to `path`: known to be open, so nothing leads to a panel. */
export function useOpen(path: string): boolean {
  const known = useBuild().data !== undefined;
  const flag = useFlag(path);
  return known && flag?.status !== "not_built";
}

/** Pages that work today, linked from every "Not built yet" panel. */
function WorksNow({ areas }: { areas: readonly AreaStatus[] }) {
  const rows = areas
    .filter((a) => a.status !== "not_built")
    .map((a) => ({
      id: a.path,
      title: a.name,
      meta: a.status === "partial" ? "Partly built" : "",
      status: null,
      href: a.path,
    }));
  return (
    <Section title="What works now">
      <RowList rows={rows} />
    </Section>
  );
}

/** The panel in place of an unbuilt page. */
function NotBuilt({ area }: { area: AreaStatus }) {
  const areas = useBuild().data?.areas ?? [];
  return (
    <Page title={area.name} subtitle="Not built yet">
      <div className="card stack not-built" role="status">
        <p className="row">
          <Construction size={18} aria-hidden="true" />
          <strong>{area.phase}</strong>
        </p>
        <p className="muted">{area.note}</p>
      </div>
      <WorksNow areas={areas} />
    </Page>
  );
}

/** A note above a partly built page. */
function PartlyBuilt({ area }: { area: AreaStatus }) {
  return (
    <div className="card not-built partial" role="note">
      <p className="row">
        <Construction size={16} aria-hidden="true" />
        <strong>Partly built. {area.phase}</strong>
      </p>
      <p className="muted small">{area.note}</p>
    </div>
  );
}

/** Shows `children` when the page is built, the panel when not, and a note when partly. */
export function BuildGate({ path, children }: { path: string; children: ReactNode }) {
  const area = useFlag(path);
  if (!area) return <>{children}</>;
  if (area.status === "not_built") return <NotBuilt area={area} />;
  return (
    <>
      <PartlyBuilt area={area} />
      {children}
    </>
  );
}
