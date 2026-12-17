---
id: wa4-note-page
kind: feature
priority: 55
steps: 100
minutes: 45
data_class: public
depends_on: [wa3-area-detail]
allowed_paths:
  - src/control_center/web/src/pages/NoteView.tsx
  - src/control_center/web/src/pages/NoteView.test.tsx
  - src/control_center/web/src/routes.tsx
checks:
  - python -c "import pathlib as p; s=p.Path('src/control_center/web/src/pages/NoteView.tsx').read_text(); [s.index(n) for n in ('useNote(','<Markdown','export default function NoteView','editor_url')]"
  - python -c "import pathlib as p; s=p.Path('src/control_center/web/src/pages/NoteView.test.tsx').read_text(); assert s.count('test(') >= 4"
  - python -c "import pathlib as p; s=p.Path('src/control_center/web/src/routes.tsx').read_text(); s.index('\"/notes/:cls/*\"')"
  - python -c "import pathlib as p; s=p.Path('src/control_center/web/src/pages/NoteView.tsx').read_text(); assert 'dangerouslySetInnerHTML' not in s"
---
# Brain: read one note

## Goal
Spec v2 §8.1: open a note read-only, rendered with the safe Markdown renderer (PR 154), with
an "Open in editor" link when one is set. Write `src/control_center/web/src/pages/NoteView.tsx`, its test, and the
route `/notes/:cls/*` (not in the nav).

## Read only these
- `sed -n 150,175p src/control_center/web/src/components/Markdown.tsx` (`<Markdown text={...} />`; never render
  HTML yourself).
- `sed -n 1,60p src/control_center/web/src/pages/AreaDetail.tsx` and `sed -n 1,30p src/control_center/web/src/pages/AreaDetail.test.tsx`.
- `grep -n "NoteView" -A14 src/control_center/web/src/api/schema.d.ts | head -20`.

## What to write
- Read `cls` and the `*` param (the rel) with `useParams`; call `useNote(cls, rel)`.
- Page title = note title; a small definition list of the front matter (`front`) except
  `type`, with keys shown as words ("next_action" -> "Next action"); the body through
  `<Markdown text={note.body} />`; when `editor_url` is set, a plain link "Open in editor"
  with `rel="noreferrer"`; a class chip ("Internal" etc.).
- A 403 (step-up needed) shows the QueryState's own step-up handling: pass nothing special;
  just use QueryState like the other pages.
- Tests (4+): title, front matter words and body text render; no editor link when
  `editor_url` is null; the link's href when set; a body with `<script>` text renders as
  text (no script element in the document).

## Rules for web tasks
- The sandbox has no Node: you cannot run vitest, tsc or eslint. Write carefully, copy the
  patterns of the example files exactly, and keep each file small. Claude runs the web checks
  in review. The checks here only confirm the pieces exist.
- TypeScript strict; no `any`; named exports for helpers, `export default` for the page.
- Prettier style: 2-space indent, double quotes, trailing commas, 100-column lines.
- Every file starts with a `/** @file ... */` comment like the example files.
- Never add a control that edits or deletes a note: the vault is read-only in Brain except
  Capture.
