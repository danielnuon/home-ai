/** @file Sample data for the vault preview endpoints. */

import { MockError } from "./errors";
import type {
  AreasOverview,
  AreaCard,
  AreaDetail,
  VaultItem,
  NoteView,
  VaultToday,
  CaptureRequest,
  CaptureResult,
} from "../api/types";
import type { MockWorld } from "./world";

const areaCards: Record<string, AreaCard> = {
  "home-yard": {
    slug: "home-yard",
    name: "Home yard",
    cls: "internal",
    open_projects: 2,
    overdue: 1,
    due_soon: 1,
    waiting: 0,
    obligations: 0,
  },
  "side-projects": {
    slug: "side-projects",
    name: "Side projects",
    cls: "public",
    open_projects: 3,
    overdue: 0,
    due_soon: 2,
    waiting: 1,
    obligations: 0,
  },
};

const notes: Record<string, NoteView> = {
  "internal/capital/garden": {
    rel: "capital/garden",
    cls: "internal",
    title: "Garden capital improvements",
    front: { area: "home-yard", priority: "high" },
    body: "Plan the new flower beds.",
    updated: "2026-12-20",
  },
  "restricted/capital/car-registration": {
    rel: "capital/car-registration",
    cls: "restricted",
    title: "Car registration renewal",
    front: { area: "home-yard", priority: "medium" },
    body: "Renew before January.",
    updated: "2026-12-20",
  },
  "public/projects/cli-tool": {
    rel: "projects/cli-tool",
    cls: "public",
    title: "CLI tool prototype",
    front: { area: "side-projects", priority: "low" },
    body: "Build a small CLI.",
    updated: "2026-12-20",
  },
};

const store: { notes: Record<string, NoteView> } = { notes };

function areaCard(slug: string): AreaCard {
  const a = areaCards[slug];
  if (!a) throw new MockError(404, "not_found", `area ${slug} not found`);
  return a;
}

function noteView(cls: string, rel: string): NoteView {
  const key = `${cls}/${rel}`;
  const n = store.notes[key];
  if (!n) throw new MockError(404, "not_found", `note ${key} not found`);
  if (n.cls === "restricted")
    throw new MockError(403, "step_up_required", `note ${key} is restricted`);
  return n;
}

export function areasOverview(_w: MockWorld): AreasOverview {
  return {
    areas: Object.values(areaCards),
    problems: 0,
    updated: "2026-12-20",
  };
}

export function areaDetail(_w: MockWorld, slug: string): AreaDetail {
  const a = areaCards[slug];
  if (!a) throw new MockError(404, "not_found", `area ${slug} not found`);
  const items: VaultItem[] = Object.values(store.notes).filter(
    (n) => n.front.area === slug,
  );
  return {
    slug: a.slug,
    name: a.name,
    cls: a.cls,
    open_projects: items,
    overdue: items,
    due_soon: items,
    waiting: items,
    obligations: items,
  };
}

export function noteViewHandler(_w: MockWorld, cls: string, rel: string): NoteView {
  return noteView(cls, rel);
}

export function vaultToday(_w: MockWorld): VaultToday {
  return {
    overdue: [],
    due_soon: [],
    waiting: [],
  };
}

export function capture(_w: MockWorld, body: Record<string, unknown>): CaptureResult {
  const area = body.area as string;
  const cls = body.cls as "public" | "internal";
  const title = body.title as string;
  const text = body.text as string | undefined;
  if (!(area in areaCards)) {
    throw new MockError(409, "refused", `area ${area} not found`);
  }
  const rel = title.toLowerCase().replace(/\s+/g, "-");
  const note: NoteView = {
    rel,
    cls,
    title,
    front: { area },
    body: text ?? "",
    updated: "2026-12-20",
  };
  store.notes[`${cls}/${rel}`] = note;
  return { rel, cls };
}
