---
id: wa1-vault-queries
kind: feature
priority: 52
steps: 100
minutes: 45
data_class: public
allowed_paths:
  - src/control_center/web/src/api/types.ts
  - src/control_center/web/src/api/queries.ts
  - src/control_center/web/src/preview/server.ts
  - src/control_center/web/src/preview/vault.ts
checks:
  - python -c "import pathlib as p; s=p.Path('src/control_center/web/src/api/types.ts').read_text(); [s.index(f'export type {n} = Schemas[\"{n}\"]') for n in ('AreasOverview','AreaCard','AreaDetail','VaultItem','NoteView','VaultToday','CaptureRequest','CaptureResult')]"
  - python -c "import pathlib as p; s=p.Path('src/control_center/web/src/api/queries.ts').read_text(); [s.index(n) for n in ('export const useAreas','export const useArea','export const useNote','export const useVaultToday','\"/areas\"','\"/vault-today\"')]"
  - python -c "import pathlib as p; s=p.Path('src/control_center/web/src/preview/server.ts').read_text(); [s.index(n) for n in ('\"/areas\":','\"/areas/:slug\":','\"/notes/:cls/*\"','\"/vault-today\":','\"/capture\":')]"
---
# Brain vault: API types, query hooks and preview data

## Goal
Spec v2 §8.1. The Python routes exist: GET `/areas`, GET `/areas/{slug}`, GET
`/notes/{cls}/{rel:path}`, GET `/vault-today`, POST `/capture`; their TypeScript shapes are
already generated in `src/control_center/web/src/api/schema.d.ts`. Add the type aliases, the query hooks, and the
preview server's sample answers.

## Read only these
- `sed -n 60,80p src/control_center/web/src/api/types.ts` (alias pattern: `export type X = Schemas["X"];`).
- `sed -n 1,40p src/control_center/web/src/api/queries.ts` and `sed -n 85,100p src/control_center/web/src/api/queries.ts` (`useResource`).
- `sed -n 30,70p src/control_center/web/src/preview/server.ts`, `sed -n 140,175p src/control_center/web/src/preview/server.ts` and
  `sed -n 360,382p src/control_center/web/src/preview/server.ts` (handler maps GET/POST, params, `match`).
- `grep -n "class MockError" -A8 src/control_center/web/src/preview/errors.ts`.
- `grep -n "Areas\|AreaCard\|VaultItem\|NoteView\|VaultToday\|Capture" -A14 src/control_center/web/src/api/schema.d.ts | head -150`
  (the shapes).

## What to write
1. `types.ts`: aliases for AreasOverview, AreaCard, AreaDetail, VaultItem, NoteView,
   VaultToday, CaptureRequest, CaptureResult (next to `LocalQueueOverview`).
2. `queries.ts`: `useAreas()` -> `["areas"]`, `/areas`; `useArea(slug: string)` ->
   `["areas", slug]`, `/areas/${encodeURIComponent(slug)}`; `useNote(cls: string, rel:
   string)` -> `["notes", cls, rel]`, `/notes/${cls}/${rel.split("/").map(encodeURIComponent).join("/")}`;
   `useVaultToday()` -> `["vault-today"]`, `/vault-today`. One-line doc comment each.
3. A new `src/control_center/web/src/preview/vault.ts` with small sample data (two areas: "home-yard" internal and
   "side-projects" public; three notes) and functions `areas()`, `area(slug)`,
   `note(cls, rel)`, `vaultToday()`, `capture(body)` returning objects of those shapes.
   Unknown area or note throws `new MockError(404, "not_found", "...")` (check MockError's
   constructor in errors.ts); restricted notes throw a 403 MockError with code
   "step_up_required". Capture refuses an unknown area with a 409 MockError "refused" and
   adds the note in memory otherwise. Use fixed ISO dates ("2026-12-20"), never `Date.now()`.
4. `server.ts`: GET handlers `"/areas"`, `"/areas/:slug"`, `"/notes/:cls/*"` and
   `"/vault-today"`, and POST `"/capture"`, calling vault.ts. If `match` has no wildcard
   support, add the smallest change to it so a final `*` segment matches the rest of the
   path into `params["*"]` (decode each segment).

## Rules for web tasks
- The sandbox has no Node: you cannot run vitest, tsc or eslint. Write carefully, copy the
  patterns of the example files exactly, and keep each file small. Claude runs the web checks
  in review. The checks here only confirm the pieces exist.
- TypeScript strict; no `any`; named exports for helpers, `export default` for the page.
- Prettier style: 2-space indent, double quotes, trailing commas, 100-column lines.
- Every file starts with a `/** @file ... */` comment like the example files.
- Never add a control that edits or deletes a note: the vault is read-only in Brain except
  Capture.
