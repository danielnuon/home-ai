---
id: wa5-capture-page
kind: feature
priority: 56
steps: 110
minutes: 50
data_class: public
depends_on: [wa4-note-page]
allowed_paths:
  - src/control_center/web/src/pages/Capture.tsx
  - src/control_center/web/src/pages/Capture.test.tsx
  - src/control_center/web/src/routes.tsx
checks:
  - python -c "import pathlib as p; s=p.Path('src/control_center/web/src/pages/Capture.tsx').read_text(); [s.index(n) for n in ('useAction','\"/capture\"','useAreas','export default function Capture','maxLength')]"
  - python -c "import pathlib as p; s=p.Path('src/control_center/web/src/pages/Capture.test.tsx').read_text(); assert s.count('test(') >= 4"
  - python -c "import pathlib as p; s=p.Path('src/control_center/web/src/routes.tsx').read_text(); s.index('route(\"/capture\", \"Capture\"')"
---
# Brain: Capture

## Goal
Spec v2 §8.1: a quick text note from the phone into the vault's captures folder, with the
area picked. Write `src/control_center/web/src/pages/Capture.tsx`, its test, and the route.

## Read only these
- `sed -n 1,100p src/control_center/web/src/pages/Backups.tsx` (`useAction` with a POST and a toast message).
- `sed -n 1,60p src/control_center/web/src/api/actions.ts` (`useAction` options and how to call it).
- `grep -n "CaptureRequest\|CaptureResult" -A10 src/control_center/web/src/api/schema.d.ts | head -30`.
- `sed -n 1,40p src/control_center/web/src/pages/Areas.tsx` (useAreas) and `sed -n 1,30p src/control_center/web/src/pages/Areas.test.tsx`.
- `grep -rn "<textarea\|<select" src/control_center/web/src/pages src/control_center/web/src/components | head -5` (form field styling).

## What to write
- A form: area `<select>` (options from `useAreas()`, label "Area"), class choice
  "Internal" (default) or "Public" (never Restricted), optional title (`maxLength={120}`),
  text `<textarea>` (`maxLength={10000}`, required). A "Save capture" button, disabled while
  the text is empty or the action is busy. POST `/capture` with `{ area, cls, title, text }`.
  On success: toast "Saved to <cls>/<rel>" and clear the text and title.
- Subtitle: "Saved as a new note in the vault's captures folder. A triage job can suggest
  where to file it."
- Route `route("/capture", "Capture", <a lucide icon such as NotebookPen>, () =>
  import("./pages/Capture"))` right after the `/areas` route.
- Tests (4+): the button is disabled with empty text; submitting sends the exact JSON body;
  success clears the text; there is no "Restricted" option.

## Rules for web tasks
- The sandbox has no Node: you cannot run vitest, tsc or eslint. Write carefully, copy the
  patterns of the example files exactly, and keep each file small. Claude runs the web checks
  in review. The checks here only confirm the pieces exist.
- TypeScript strict; no `any`; named exports for helpers, `export default` for the page.
- Prettier style: 2-space indent, double quotes, trailing commas, 100-column lines.
- Every file starts with a `/** @file ... */` comment like the example files.
- Never add a control that edits or deletes a note: the vault is read-only in Brain except
  Capture.
