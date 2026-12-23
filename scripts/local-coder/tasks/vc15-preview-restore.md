---
id: vc15-preview-restore
kind: fix
risk: R1
priority: 11
steps: 25
minutes: 15
data_class: public
depends_on: [vc11-preview-capture-check]
allowed_paths:
  - src/control_center/web/src/preview/vault.ts
checks:
  - grep -q "export function areasOverview" src/control_center/web/src/preview/vault.ts
  - grep -q "open_projects: l.open_projects.length" src/control_center/web/src/preview/vault.ts
  - grep -q "function checkArea" src/control_center/web/src/preview/vault.ts
  - "! grep -q AreasResponse src/control_center/web/src/preview/vault.ts"
---
# Browser preview: put back the area lists

## Finding
The last change to src/control_center/web/src/preview/vault.ts did more than it was asked. It renamed `areasOverview` (server.ts calls it), used a type `AreasResponse` that does not exist, and made `lists` return whole notes in place of items, without `open_projects`. The preview no longer compiles.

## Goal
Replace everything from `function lists(` up to, not including, the comment `/** GET /areas/:slug. */` with exactly this:

```ts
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
```

Leave `checkArea`, `capture` and the rest of the file as they are. Node is not installed in your sandbox; the reviewer runs the web checks.

## Read only these
- `sed -n 60,135p src/control_center/web/src/preview/vault.ts`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
Every check above passes in /work. Then submit.
