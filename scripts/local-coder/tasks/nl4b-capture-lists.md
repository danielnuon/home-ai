---
id: nl4b-capture-lists
kind: feature
risk: R1
priority: 9
steps: 60
minutes: 40
data_class: public
gates: [done:nl4a-recent-list, done:vc12-capture-class-picker]
allowed_paths:
  - src/control_center/web/src/pages/Capture.tsx
  - src/control_center/web/src/pages/Capture.test.tsx
  - src/control_center/web/src/preview/vault.ts
  - src/control_center/web/src/preview/server.ts
checks:
  - grep -q 'Drafts to review' src/control_center/web/src/pages/Capture.tsx
  - grep -q 'vault-recent' src/control_center/web/src/preview/server.ts
  - grep -q 'vault-recent/drafts' src/control_center/web/src/pages/Capture.test.tsx
---
# Capture page: show recent captures and drafts to review

## Goal
After saving a capture the Owner must see it there, and a job's draft must be findable. Your sandbox has no Node; the reviewer runs the web checks.

1. src/control_center/web/src/pages/Capture.tsx: in the `Capture` page, after the `QueryState` that holds the form, add `<RecentNotes folder="captures" title="Recent captures" empty="Nothing captured yet." />` and `<RecentNotes folder="drafts" title="Drafts to review" empty="No drafts yet." />`. Import it from `./capture/RecentNotes`. They show also when no area can be picked.
2. The vault service indexes a new file within about 5 seconds, so loading the list at once would miss it. After a save, in `CaptureForm`, load it again after 6 seconds: `window.setTimeout(() => void client.invalidateQueries({ queryKey: ["vault-recent"] }), INDEX_WAIT_MS)`, with `const client = useQueryClient()` and a commented `INDEX_WAIT_MS = 6000` at the top of the file.
3. src/control_center/web/src/pages/Capture.test.tsx: every `fakeServer({ ... })` also needs `"GET /api/v1/vault-recent/captures"` and `"GET /api/v1/vault-recent/drafts"`, each answering `{ notes: [] }`. Put them in one constant and spread it. Add one test: a draft in the second answer shows as a link under "Drafts to review". Change nothing else.
4. src/control_center/web/src/preview/vault.ts: `vaultRecent(folder)` answers the captured notes for `captures` and one sample for `drafts`: add to `NOTES` the internal note `drafts/roofer-email.md`, type `note`, title `Email to the roofer`. Every entry has the fixed `written` of `2026-12-17T08:00:00Z`.
5. src/control_center/web/src/preview/server.ts: `"/vault-recent/:folder"` after `/vault-today`.

## Read only these
- `grep -n "The Capture page" -A14 src/control_center/web/src/pages/Capture.tsx`
- `sed -n 1,16p src/control_center/web/src/pages/Capture.tsx`
- `sed -n 1,80p src/control_center/web/src/pages/Capture.test.tsx`
- `grep -n "useQueryClient" src/control_center/web/src/api/actions.ts`
- `sed -n 50,75p src/control_center/web/src/pages/Capture.tsx`
- `cat src/control_center/web/src/pages/capture/RecentNotes.tsx`
- `sed -n 20,58p src/control_center/web/src/preview/vault.ts`
- `sed -n 122,165p src/control_center/web/src/preview/vault.ts`
- `sed -n 160,168p src/control_center/web/src/preview/server.ts`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never print or put a title, an id or a path from a row or note in an error message unless the docstring says so.

## Done when
Every check above passes in /work. Then submit.
