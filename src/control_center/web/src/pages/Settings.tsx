/**
 * @file Settings: an index of every setting, each changeable here and on the page that owns it
 * (spec 7.16, rule 7).
 *
 * On a phone it is reached from More, which lists the pages the bottom bar has no room for; it no
 * longer doubles as that list (decision 188).
 */
import { Brain, ChevronRight } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { useSettings } from "../api/queries";
import type { Setting } from "../api/types";
import { Page, Section } from "../components/Page";
import { Trends } from "../components/Trends";
import { QueryState } from "../components/QueryState";
import { SettingRow } from "../components/SettingControl";
import { ROUTES } from "../routes";
import { ExportData } from "./settings/ExportData";

/** Where deleted things wait, and what this phone keeps offline. */
function YourData() {
  const rows = [
    {
      path: "/trash",
      label: "Recently deleted",
      note: "Restore anything deleted in the last 30 days",
    },
    {
      path: "/offline",
      label: "Offline pack",
      note: "What your phone keeps for when the Mac is away",
    },
  ];
  return (
    <Section title="Your data">
      <nav className="list" aria-label="Your data">
        {rows.map((row) => (
          <Link key={row.path} to={row.path} className="list-row">
            <span className="grow stack" style={{ ["--gap" as string]: "2px" }}>
              <span className="row-title">{row.label}</span>
              <span className="muted small">{row.note}</span>
            </span>
            <ChevronRight size={16} className="muted" aria-hidden="true" />
          </Link>
        ))}
        <ExportData />
      </nav>
    </Section>
  );
}

/** Settings grouped by category, in the order they first appear. */
function byCategory(settings: Setting[]): [string, Setting[]][] {
  const groups = new Map<string, Setting[]>();
  settings.forEach((setting) =>
    groups.set(setting.category, [...(groups.get(setting.category) ?? []), setting]),
  );
  return [...groups];
}

/** One setting, linking to its owner page unless that is Settings itself. */
function IndexRow({ setting }: { setting: Setting }) {
  const owner = ROUTES.find((page) => page.path === `/${setting.owner_page}`);
  const link = owner && owner.path !== "/settings" && (
    <Link to={owner.path} className="chip link-chip">
      {owner.label}
      <ChevronRight size={14} aria-hidden="true" />
    </Link>
  );
  return <SettingRow setting={setting} owner={link} />;
}

/** The Settings page. */
export default function Settings() {
  const query = useSettings();
  const [filter, setFilter] = useState("");
  const matches = (setting: Setting) =>
    `${setting.label} ${setting.note} ${setting.category}`
      .toLowerCase()
      .includes(filter.trim().toLowerCase());

  return (
    <Page title="Settings">
      <QueryState query={query}>
        {(index) => (
          <>
            <input
              className="field"
              type="search"
              aria-label="Find a setting"
              placeholder="Find a setting"
              value={filter}
              onChange={(event) => setFilter(event.target.value)}
            />
            {byCategory(index.settings.filter(matches)).map(([category, settings]) => (
              <Section key={category} title={category}>
                <div className="list">
                  {settings.map((setting) => (
                    <IndexRow key={setting.key} setting={setting} />
                  ))}
                </div>
              </Section>
            ))}
            <Section title="Memory">
              <nav className="list" aria-label="Memory">
                <Link to="/chat?view=memory" className="list-row">
                  <Brain size={18} aria-hidden="true" />
                  <span className="grow">Your saved notes</span>
                  <ChevronRight size={16} className="muted" aria-hidden="true" />
                </Link>
              </nav>
            </Section>
            <YourData />
            <Trends page="settings" />
            <Section title="Hard limits" aside="From policy.yaml; change only at the desk">
              <dl className="list facts">
                {index.hard_limits.map((limit) => (
                  <div key={limit.name} className="list-row">
                    <dt className="grow">{limit.name}</dt>
                    <dd className="muted">{limit.value}</dd>
                  </div>
                ))}
              </dl>
            </Section>
          </>
        )}
      </QueryState>
    </Page>
  );
}
