/**
 * @file The preview's vault: three areas and a few notes, so Areas, a note, Today's "Due and
 * waiting" and Quick notes can be tried without the Mac. Dates are fixed; the preview never reads a
 * real vault. Captures are kept in memory until the page reloads.
 */
import type { components } from "../api/schema";
import { notFound, refused, stepUpRequired } from "./errors";

type S = components["schemas"];
type Cls = S["VaultItem"]["cls"];

interface SampleNote {
  cls: Cls;
  rel: string;
  area: string;
  title: string;
  front: Record<string, string>;
  body: string;
}

const AREAS: S["CaptureDestination"][] = [
  { slug: "home-yard", name: "Home and yard", cls: "internal" },
  { slug: "reading", name: "Reading and learning", cls: "internal" },
  { slug: "side-projects", name: "Side projects", cls: "public" },
];

const NOTES: SampleNote[] = [
  {
    cls: "internal",
    rel: "projects/roof-repair.md",
    area: "home-yard",
    title: "Roof repair",
    front: { type: "project", status: "active", due: "2026-12-10", next_action: "Call the roofer" },
    body: "# Roof repair\n\nThe north side leaks in heavy rain.\n\n- [ ] Get two quotes\n",
  },
  {
    cls: "internal",
    rel: "projects/gutters.md",
    area: "home-yard",
    title: "Clean the gutters",
    front: { type: "project", status: "waiting", next_action: "Waiting on the city" },
    body: "# Clean the gutters\n",
  },
  {
    cls: "public",
    rel: "projects/garden-planner.md",
    area: "side-projects",
    title: "Garden planner app",
    front: { type: "project", status: "active", due: "2026-12-20" },
    body: "# Garden planner app\n\nA small app to plan the beds.\n",
  },
  {
    cls: "internal",
    rel: "captures/furnace-filter.md",
    area: "home-yard",
    title: "Change the furnace filter",
    front: { type: "note", area: "home-yard" },
    body: "The filter by the stairs is grey. Buy two and swap one before the cold week.\n",
  },
  {
    cls: "internal",
    rel: "captures/soil-book.md",
    area: "reading",
    title: "Book about soil",
    front: { type: "note", area: "reading" },
    body: "Mentioned on the radio.\n",
  },
  {
    cls: "internal",
    rel: "drafts/roofer-email.md",
    area: "home-yard",
    title: "Email to the roofer",
    front: { type: "note", area: "home-yard" },
    body: "Hello, here are the photos of the north side.\n",
  },
];

const captured: SampleNote[] = [];

const TODAY = "2026-12-17";
const SOON = "2026-12-24";

function item(note: SampleNote, detail = ""): S["VaultItem"] {
  return {
    rel: note.rel,
    cls: note.cls,
    title: note.title,
    due: note.front.due ?? null,
    detail,
    area: note.area,
  };
}

function lists(slug: string | null) {
  const notes = [...NOTES, ...captured].filter((n) => slug === null || n.area === slug);
  const open = (n: SampleNote) => n.front.status === "active" || n.front.status === "waiting";
  const due = (n: SampleNote) => n.front.due ?? "";
  const isProject = (n: SampleNote) => n.front.type === "project";
  return {
    open_projects: notes
      .filter((n) => isProject(n) && open(n))
      .map((n) => item(n, n.front.next_action ?? "")),
    overdue: notes
      .filter((n) => isProject(n) && open(n) && due(n) !== "" && due(n) < TODAY)
      .map((n) => item(n)),
    due_soon: notes
      .filter((n) => isProject(n) && open(n) && due(n) >= TODAY && due(n) <= SOON)
      .map((n) => item(n)),
    waiting: notes
      .filter((n) => n.front.status === "waiting")
      .map((n) => item(n, n.front.next_action ?? "")),
    obligations: [] as S["VaultItem"][],
  };
}

/** GET /areas. */
export function areasOverview(): S["AreasOverview"] {
  const areas = AREAS.map((a) => {
    const l = lists(a.slug);
    return {
      ...a,
      open_projects: l.open_projects.length,
      overdue: l.overdue.length,
      due_soon: l.due_soon.length,
      waiting: l.waiting.length,
      obligations: l.obligations.length,
      last_activity: "2026-12-17T08:00:00Z",
      locked: false,
    };
  });
  // As the real vault: only internal notes have a captures folder.
  const destinations = AREAS.filter((a) => a.cls === "internal");
  return { areas, destinations, problems: 0, updated: "2026-12-17T08:00:00Z" };
}
/** GET /areas/:slug. */
export function areaDetail(slug: string): S["AreaDetail"] {
  const area = AREAS.find((a) => a.slug === slug);
  if (!area) throw notFound("No such area.");
  return { ...area, ...lists(slug) };
}

/** GET /notes/:cls/*. */
export function noteView(cls: string, rel: string): S["NoteView"] {
  if (cls === "restricted") throw stepUpRequired("Restricted notes need your passkey.");
  const note = [...NOTES, ...captured].find((n) => n.cls === cls && n.rel === rel);
  if (!note) throw notFound("That note doesn't exist.");
  return {
    rel,
    cls: note.cls,
    title: note.title,
    front: note.front,
    body: note.body,
    editor_url: null,
  };
}

/** GET /vault-today. */
export function vaultToday(): S["VaultToday"] {
  const l = lists(null);
  return { overdue: l.overdue, due_soon: l.due_soon, waiting: l.waiting };
}

/** Check that the area exists and matches the expected class. */
function checkArea(slug: string, cls: Cls): void {
  const area = AREAS.find((a) => a.slug === slug);
  if (!area) throw refused("No such area.");
  if (area.cls !== cls) throw refused("Area class mismatch.");
}

/** POST /capture. */
export function capture(body: Record<string, unknown>): S["CaptureResult"] {
  const area = typeof body.area === "string" ? body.area : "";
  const text = typeof body.text === "string" ? body.text : "";
  const cls = body.cls === "public" ? "public" : "internal";
  checkArea(area, cls);
  if (!text.trim()) throw refused("Write the note first.");
  const title =
    (typeof body.title === "string" && body.title) ||
    text.split("\n")[0]?.slice(0, 60) ||
    "Quick note";
  const rel = `captures/preview-${captured.length + 1}.md`;
  captured.push({
    cls,
    rel,
    area,
    title,
    front: { type: "note", area },
    body: `# ${title}\n\n${text}\n`,
  });
  return { rel, cls };
}

/** GET /vault-recent/:folder. */
export function vaultRecent(folder: string): S["RecentNotes"] {
  const notes = [...captured].reverse().concat(NOTES);
  return {
    notes: notes
      .filter((n) => n.rel.startsWith(`${folder}/`))
      .map(({ cls, rel, title, area }) => ({
        cls,
        rel,
        title,
        area,
        written: "2026-12-17T08:00:00Z",
      })),
  };
}

/** POST /capture/file: the same moves and refusals as the server, on the sample notes. */
export function fileCapture(body: S["FileCaptureRequest"]): S["FileCaptureResult"] {
  const note = [...NOTES, ...captured].find((n) => n.cls === body.cls && n.rel === body.rel);
  if (!note) throw notFound("That note isn't there any more.");
  if (note.cls === "public") throw refused("Only a quick note can be filed.");
  if (!AREAS.some((a) => a.slug === body.area && a.cls === note.cls)) {
    throw refused("That area is not in that class.");
  }
  note.rel = note.rel.replace("captures/", body.kind === "project" ? "projects/" : "notes/");
  note.area = body.area;
  note.front = { type: body.kind, area: body.area };
  if (body.kind !== "note") note.front.status = "active";
  if (body.due) note.front.due = body.due;
  return { rel: note.rel, cls: "internal", change: "chg-20261217-080000-000001" };
}

let jobs = 0;

/** POST /capture/jobs: nothing runs in the preview. */
export function startJob(): S["JobStarted"] {
  jobs += 1;
  return { id: `job-20261217-080000-${String(jobs).padStart(6, "0")}` };
}
