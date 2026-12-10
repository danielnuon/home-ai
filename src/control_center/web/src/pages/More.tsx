/**
 * @file More: the phone's way to every page that is not on the bottom bar (spec 7.12; decision 188).
 *
 * The pages sit in a few short, named groups instead of one long list, so the eye finds a page by
 * what it is for: what needs you, your household, the Mac, accounts and money, and help. Settings
 * is one row in the last group with its own gear; it is no longer this page. The platform's state
 * and Stop all share one quiet line at the top, as the phone has no sidebar to hold them.
 *
 * Any page in the navigation that no group names falls into "Other", so a new page is always
 * reachable from here even before it is given a group.
 */
import { ChevronRight } from "lucide-react";
import { Link } from "react-router-dom";
import { usePlatform } from "../api/queries";
import type { StatusLabel } from "../api/types";
import { Page, Section } from "../components/Page";
import { TAB_PATHS, type PageRoute } from "../routes";
import { useNavRoutes } from "../shell/Navigation";
import { StopControl } from "../shell/StopControl";

/** The groups, in order, and the pages each holds, in order. */
export const MORE_GROUPS: { title: string; paths: string[] }[] = [
  { title: "Needs you", paths: ["/approvals", "/decisions", "/live"] },
  { title: "Your household", paths: ["/personal", "/finance", "/contacts", "/schedule"] },
  {
    title: "The Mac",
    paths: ["/system", "/models", "/services", "/backups", "/maintenance", "/agents", "/updates"],
  },
  { title: "Accounts and money", paths: ["/connections", "/spend", "/security"] },
  { title: "Help and setup", paths: ["/setup", "/docs", "/library", "/settings"] },
];

/** The pages More lists, grouped; empty groups are left out. */
export function groupPages(pages: PageRoute[]): { title: string; pages: PageRoute[] }[] {
  const listed = pages.filter((page) => !TAB_PATHS.includes(page.path));
  const named = new Set(MORE_GROUPS.flatMap((group) => group.paths));
  const groups = MORE_GROUPS.map((group) => ({
    title: group.title,
    pages: group.paths.flatMap((path) => listed.filter((page) => page.path === path)),
  }));
  groups.push({ title: "Other", pages: listed.filter((page) => !named.has(page.path)) });
  return groups.filter((group) => group.pages.length > 0);
}

/** One page's row: icon, name, its badge when it has one, and the chevron. */
function PageRow({ page, badge }: { page: PageRoute; badge: StatusLabel | undefined }) {
  return (
    <Link to={page.path} className="list-row">
      <page.icon size={18} className="muted" aria-hidden="true" />
      <span className="grow">{page.label}</span>
      {badge && <span className={`small status-${badge.status}`}>{badge.label}</span>}
      <ChevronRight size={16} className="muted" aria-hidden="true" />
    </Link>
  );
}

/** The More page. */
export default function More() {
  const badges = (usePlatform().data?.badges ?? {}) as Record<string, StatusLabel>;
  const groups = groupPages(useNavRoutes());
  return (
    <Page title="More">
      <div className="card more-state">
        <StopControl />
      </div>
      {groups.map((group) => (
        <Section key={group.title} title={group.title}>
          <nav className="list" aria-label={group.title}>
            {group.pages.map((page) => (
              <PageRow
                key={page.path}
                page={page}
                badge={page.badge ? badges[page.badge] : undefined}
              />
            ))}
          </nav>
        </Section>
      ))}
    </Page>
  );
}
