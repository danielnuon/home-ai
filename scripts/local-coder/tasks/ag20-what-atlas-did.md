---
id: ag20-what-atlas-did
kind: feature
risk: R2
priority: 70
steps: 90
minutes: 50
data_class: public
depends_on: [ag19-atlas-suggests]
gates: [done:uc9-show-change-route, done:uc7-undo-routes]
allowed_paths:
  - src/control_center/web/src/api/types.ts
  - src/control_center/web/src/api/queries.ts
  - src/control_center/web/src/routes.tsx
  - src/control_center/web/src/pages/More.tsx
  - src/control_center/web/src/pages/AtlasDid.tsx
  - src/control_center/web/src/pages/AtlasDid.test.tsx
  - src/control_center/web/src/pages/atlas/atlas.css
  - src/control_center/web/src/preview/server.ts
  - src/control_center/web/src/preview/vault.ts
checks:
  - grep -q "useAtlasChanges" src/control_center/web/src/api/queries.ts
  - grep -q "What Atlas did" src/control_center/web/src/routes.tsx
  - grep -q "Undo this change" src/control_center/web/src/pages/AtlasDid.tsx
  - grep -q "Put the change back" src/control_center/web/src/pages/AtlasDid.tsx
  - grep -q "Pause Atlas" src/control_center/web/src/pages/AtlasDid.tsx
  - grep -q "at-text" src/control_center/web/src/pages/atlas/atlas.css
  - grep -q "Compare versions" src/control_center/web/src/pages/AtlasDid.test.tsx
---
# Brain page: What Atlas did

## Goal
The Owner approved a picture of this page: every change Atlas made, each with its undo. Node is not installed in your sandbox, so you can't run the web tests. Write carefully; the reviewer regenerates `schema.d.ts`, runs them and compares the page with the picture the Owner approved.
1. src/control_center/web/src/api/queries.ts: `useAtlasChanges` with key `["atlas", "changes"]` and path `/atlas/changes`, and `useVaultChange(change: string | null)` with key `["atlas", "versions", change]` and path `/vault-changes/<change>`, enabled only with a change. src/control_center/web/src/api/types.ts: export `VaultChangeDetail`.
2. Create src/control_center/web/src/pages/AtlasDid.tsx (new), a page `What Atlas did` with the subtitle "Every change you approved. Each one can be undone." and a `Section` titled `Changes`: `QueryState`, then a `list` of `<button type="button" className="list-row at-row">`, one per change: the title, and under it in `muted small` the time (`Today, 6:12 AM`, `Yesterday, 5:41 PM`, else `Sunday, December 20, 5:36 PM`, in the browser's time zone) and ` · undone`, ` · you edited this note since` for `edited`, or nothing. An empty list says "Atlas hasn't changed anything yet."
3. A press opens a `Sheet` with the title: "You approved this · <time>", one `ChangeLines` per note with the labels `Before` and `What Atlas changed`, and exactly one of:
   - `undone` with a `redo`: **Put the change back**, which sends `POST /vault-changes/<redo>/undo`; without a `redo` the line "This change was undone.";
   - `blocked_by`: the line "Atlas changed this note again later. Undo “<blocked_by>” first.";
   - `edited`: "You edited this note after Atlas did, so undo won't overwrite it." and **Compare versions**, which loads `useVaultChange` and shows for each note the text `Before Atlas`, `After Atlas` and `Now` in three `<pre className="card at-text">` with those headings (`There is no such note.` for a missing one). Nothing there writes;
   - else **Undo this change**, which sends `POST /vault-changes/<change>/undo`.
4. Both undo buttons use `useAction` with `refresh: ["atlas", "areas", "notes", "vault-today"]` and the toasts "Undone. The note is back as it was." and "The change is back."; when it worked the sheet closes. A refusal shows its reason and refreshes nothing by itself. Buttons are disabled while a request runs.
5. Under the list a `Section` titled `Looking for suggestions` with one line and one button: "Atlas looks at your public and internal notes three times a day. It never looks at finance, health or rental notes." with **Pause Atlas**, or "Atlas is paused. Suggestions already on Today stay." with **Start again**. It reads `paused` from `useAtlasSuggestions` and sends `POST /atlas/pause` with `{"paused": true}` or `false`, refreshing `atlas`.
6. src/control_center/web/src/pages/atlas/atlas.css (new with ag19, so it is there): add `.at-text { white-space: pre-wrap; overflow-wrap: anywhere; max-height: 40vh; overflow-y: auto; margin: 0; }`.
7. src/control_center/web/src/routes.tsx: after `/capture`, `route("/atlas", "What Atlas did", History, () => import("./pages/AtlasDid"))` with `History` from `lucide-react`. src/control_center/web/src/pages/More.tsx: `"/atlas"` after `"/capture"` in "Your household".
8. src/control_center/web/src/preview/server.ts and src/control_center/web/src/preview/vault.ts: answers for `/atlas/suggestions` (none, not paused) and `/atlas/changes` (none), as `/vault-today` has.
All note text is plain text in JSX.

## Tests
Create src/control_center/web/src/pages/AtlasDid.test.tsx in the style of src/control_center/web/src/pages/today/VaultSection.test.tsx.
- A change that stands: Undo this change sends one POST to its `change`, and the sheet closes.
- An undone one sends its `redo`; without one there is no button.
- A blocked one names the later change and has no undo button.
- An edited one has no undo button; Compare versions shows the three texts and only GET requests were sent.
- A refused undo shows the reason and the sheet stays open.
- Pause sends `true`; while paused the button says Start again and sends `false`.
- An empty list shows its sentence. Text with `<script>` shows as those characters.

## Read only these
- `cat src/control_center/web/src/pages/atlas/ChangeLines.tsx`
- `cat src/control_center/web/src/pages/atlas/AtlasSuggests.tsx`
- `sed -n 1,45p src/control_center/web/src/pages/today/VaultSection.test.tsx`
- `grep -n 'useAtlasSuggestions\|function useResource' -A8 src/control_center/web/src/api/queries.ts`
- `sed -n '/^class AtlasChange/,/^class JobNote/p' src/control_center/contract/vault.py`
- `grep -n 'capture' src/control_center/web/src/routes.tsx src/control_center/web/src/pages/More.tsx`
- `grep -n 'vault-today\|vaultToday' -A6 src/control_center/web/src/preview/server.ts src/control_center/web/src/preview/vault.ts`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. The docstrings are the contract: follow them exactly, and never change one, a method's included. No network, no new packages, only made-up values. Never put a note's title, path or text in an error message or a log. This handles private notes: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
