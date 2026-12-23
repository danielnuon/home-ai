---
id: ag19-atlas-suggests
kind: feature
risk: R2
priority: 70
steps: 90
minutes: 50
data_class: public
gates: [done:ag18-atlas-routes]
allowed_paths:
  - src/control_center/web/src/api/types.ts
  - src/control_center/web/src/api/queries.ts
  - src/control_center/web/src/pages/Today.tsx
  - src/control_center/web/src/pages/atlas/ChangeLines.tsx
  - src/control_center/web/src/pages/atlas/AtlasSuggests.tsx
  - src/control_center/web/src/pages/atlas/AtlasSuggests.test.tsx
  - src/control_center/web/src/pages/atlas/atlas.css
checks:
  - grep -q "useAtlasSuggestions" src/control_center/web/src/api/queries.ts
  - grep -q "<AtlasSuggests />" src/control_center/web/src/pages/Today.tsx
  - grep -q "Nothing changes until you approve" src/control_center/web/src/pages/atlas/AtlasSuggests.tsx
  - grep -q "export function lineWords" src/control_center/web/src/pages/atlas/ChangeLines.tsx
  - grep -q "at-after" src/control_center/web/src/pages/atlas/atlas.css
  - grep -q "never" src/control_center/web/src/pages/atlas/AtlasSuggests.test.tsx
---
# Today: Atlas suggests

## Goal
The Owner approved a picture of this: a section on Today with at most 6 rows, and a sheet for each. Node is not installed in your sandbox, so you can't run the web tests. Write carefully; the reviewer regenerates `schema.d.ts`, runs them and compares the page with the picture the Owner approved.
1. src/control_center/web/src/api/types.ts: export `AtlasSuggestion`, `AtlasSuggestions`, `AtlasChange`, `AtlasChanges` and `NoteLines` as the other types are. src/control_center/web/src/api/queries.ts: `useAtlasSuggestions` with key `["atlas", "suggestions"]` and path `/atlas/suggestions`.
2. Create src/control_center/web/src/pages/atlas/ChangeLines.tsx (new): `ChangeLines({ note, labels = ["Now", "After"] })` for one `NoteLines`. A `div` with the classes `card stack at-diff`: the note's title in `<p className="row-title">`, then, when there are `removed` lines, a `div` with the first label in `<p className="muted small">` and one `<p>` per line, then the same for `added` in a `div` with class `at-after` and the second label. A `moved` note starts these two with `in: <place>`: the first folder of `came_from` and of `rel`, written `Quick notes`, `Notes` or `Projects`. When `removed` is empty and `added` isn't, for a `changed` or `moved` note, the first block says `Not set`. It also exports `lineWords(line: string): string`: `next_action: x` becomes `next step: x`, and `due: 2026-12-26` becomes `due: Friday, December 26` (with `Intl.DateTimeFormat("en-US", { weekday: "long", month: "long", day: "numeric", timeZone: "UTC" })`); every other line stays exactly as it is, and a blank one shows as a no-break space. No line is ever left out.
3. Create src/control_center/web/src/pages/atlas/AtlasSuggests.tsx (new): `AtlasSuggests()`. While loading, on an error, or with no suggestions it renders nothing, as `VaultSection` does. Otherwise `<Section title="Atlas suggests" to={{ path: "/atlas", label: "What Atlas did" }}>` with a `div` of class `list` and one `<button type="button" className="list-row at-row">` per suggestion: the title, under it `why` in `muted small` (for an `asked` one "Making the change…", for one with a `problem` that text), and a `ChevronRight`.
4. A press opens a `Sheet` with the suggestion's title: a line `muted small` with what it is and the area (`Change a note`, `Finish a task` for note.done, `Move a quick note` for note.file, `Add a note` for note.create, then ` · ` and the area when there is one), a row with `<Avatar department="personal" state="idle" name="Atlas" size={40} />` and `why`, the `problem` if any, one `ChangeLines` per note, and a row with **Approve** (`btn primary block`) and **Not now** (`btn block`). Below them **Don't suggest this again** (`btn ghost`) and the line "Nothing changes until you approve. You can undo it later from What Atlas did."
5. Approve sends `POST /atlas/suggestions/<id>/approve` through `useAction` with `refresh: ["atlas"]` and the toast "Approved. Atlas makes the change in a few seconds."; when it worked the sheet closes, and after 15 seconds `["atlas"]` is invalidated once more (clear the timer when the section goes away). Not now and Don't suggest this again send `.../dismiss` with `answer` `later` or `never`, and close the sheet too. Every button is disabled while a request runs, and all of them for an `asked` suggestion, whose sheet says "Making the change…".
6. The open suggestion is kept by id, so the sheet closes when it is no longer in the list, and shows the new text if it changed.
7. `why`, titles and lines are plain text in JSX: no Markdown, no link, no `dangerouslySetInnerHTML`.
8. Create src/control_center/web/src/pages/atlas/atlas.css (new) with these rules, imported by both components:
```
.at-row { width: 100%; text-align: left; background: none; border-inline: 0; border-bottom: 0; font: inherit; color: inherit; cursor: pointer; }
.at-row:first-child { border-top: 0; }
.at-sheet { --gap: var(--space-4); }
.at-diff { --gap: var(--space-3); }
.at-diff p { margin: 0; overflow-wrap: anywhere; }
.at-after { border-left: 3px solid var(--accent-fill); padding-left: var(--space-3); }
```
9. src/control_center/web/src/pages/Today.tsx: `<AtlasSuggests />` between `<Alerts ... />` and `<VaultSection />`.

## Tests
Create src/control_center/web/src/pages/atlas/AtlasSuggests.test.tsx in the style of src/control_center/web/src/pages/today/VaultSection.test.tsx.
- Three suggestions give three buttons; a 404 `not_built` answer and an empty list give nothing.
- Opening one shows both blocks of lines with `next step:` and the written-out date, and nothing was sent yet.
- Approve sends one POST to the right path and closes the sheet; Not now sends `later`, Don't suggest this again sends `never`.
- A refusal shows its reason in a toast and the sheet stays open.
- An `asked` suggestion has its buttons disabled.
- `why` with `[x](https://example.com)` and `<b>` shows as those exact characters, with no link.
- `lineWords`: the two changed forms, a line it doesn't know, `due: soon`, and a blank line. A `moved` note shows `in: Quick notes` and `in: Notes`.

## Read only these
- `cat src/control_center/web/src/pages/today/VaultSection.tsx`
- `sed -n 1,45p src/control_center/web/src/pages/today/VaultSection.test.tsx`
- `grep -n 'useVaultToday' -B2 -A2 src/control_center/web/src/api/queries.ts`
- `grep -n 'Vault' src/control_center/web/src/api/types.ts`
- `sed -n 18,71p src/control_center/web/src/api/actions.ts`
- `sed -n 17,32p src/control_center/web/src/components/Sheet.tsx`
- `grep -n 'VaultSection\|<Alerts' src/control_center/web/src/pages/Today.tsx`
- `sed -n '/^SuggestionId/,/^class AtlasSuggestions/p' src/control_center/contract/vault.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. The docstrings are the contract: follow them exactly, and never change one, a method's included. No network, no new packages, only made-up values. Never put a note's title, path or text in an error message or a log. This handles private notes: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
