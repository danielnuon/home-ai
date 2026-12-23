---
id: nl4a-recent-list
kind: feature
risk: R1
priority: 9
steps: 50
minutes: 35
data_class: public
gates: [done:nl3b-recent-route]
allowed_paths:
  - src/control_center/web/src/api/types.ts
  - src/control_center/web/src/api/queries.ts
  - src/control_center/web/src/pages/capture/RecentNotes.tsx
  - src/control_center/web/src/pages/capture/RecentNotes.test.tsx
checks:
  - grep -q 'vault-recent' src/control_center/web/src/api/queries.ts
  - grep -q 'export function RecentNotes' src/control_center/web/src/pages/capture/RecentNotes.tsx
  - test -s src/control_center/web/src/pages/capture/RecentNotes.test.tsx
---
# Brain pages: a list of recent notes

## Goal
A small component that lists the newest captures or drafts, each a link to the note. Your sandbox has no Node, so write plain, small TypeScript in the style of the files below; the reviewer runs the web checks.

1. src/control_center/web/src/api/types.ts: `export type RecentNote = Schemas["RecentNote"];` and `export type RecentNotes = Schemas["RecentNotes"];` after `VaultToday`.
2. src/control_center/web/src/api/queries.ts: `useVaultRecent(folder: "captures" | "drafts")`, a `useResource<T.RecentNotes>` with key `["vault-recent", folder]` and path `/vault-recent/<folder>`, with a one-line doc comment.
3. Create src/control_center/web/src/pages/capture/RecentNotes.tsx, exporting `RecentNotes({ folder, title, empty })`. It uses `useVaultRecent(folder)`, `Section`, `QueryState` and `RowList`. A row has the note's title, a meta of `<area> · <class>` (the class alone without an area), `status: null` and the link `/notes/<cls>/<rel>`. With no notes it shows `empty` in `<p className="list empty">`. Every row is a link, because it looks like one. Start with a `@file` comment.
4. Create src/control_center/web/src/pages/capture/RecentNotes.test.tsx with `fakeServer` and `renderPage`: two notes give two links with the right `href`; an empty list shows the `empty` text; a note without an area shows only its class.

## Read only these
- `cat src/control_center/web/src/pages/today/VaultSection.tsx`
- `sed -n 1,42p src/control_center/web/src/pages/AreaDetail.tsx`
- `sed -n 1,45p src/control_center/web/src/pages/Capture.test.tsx`
- `grep -n "QueryState" src/control_center/web/src/pages/Capture.tsx`
- `sed -n 172,190p src/control_center/web/src/api/queries.ts`
- `sed -n 74,81p src/control_center/web/src/api/types.ts`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never print or put a title, an id or a path from a row or note in an error message unless the docstring says so.

## Done when
Every check above passes in /work. Then submit.
