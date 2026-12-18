---
id: uv1-vault-locked-ui
kind: feature
priority: 34
steps: 80
minutes: 40
data_class: public
allowed_paths:
  - src/control_center/web/src/pages/Areas.tsx
  - src/control_center/web/src/pages/Areas.test.tsx
  - src/control_center/web/src/pages/AreaDetail.tsx
  - src/control_center/web/src/pages/NoteView.tsx
checks:
  - grep -q "locked" src/control_center/web/src/pages/Areas.tsx
  - grep -q "unlockPath" src/control_center/web/src/pages/AreaDetail.tsx
  - grep -q "unlockPath" src/control_center/web/src/pages/NoteView.tsx
---
# Areas: show restricted areas as locked, and open them with the passkey

## Goal
Restricted areas now come back from `GET /areas` as cards with `locked: true` (counts all 0).
Edit ONLY the four files in allowed_paths (the Area page is `AreaDetail.tsx`, the note page
`NoteView.tsx`). Show them, and let their Area page and restricted notes open with the passkey. Node is not
installed in your sandbox, so you cannot run the web tests. Write carefully; Claude runs them
in review.

## Read only these
- `cat src/control_center/web/src/pages/Areas.tsx`
- `sed -n 1,60p src/control_center/web/src/pages/Areas.test.tsx`
- `grep -n "QueryState" -B2 -A6 src/control_center/web/src/pages/AreaDetail.tsx src/control_center/web/src/pages/NoteView.tsx`
- `sed -n 13,22p src/control_center/web/src/components/QueryState.tsx` (the `unlockPath` prop).
  If a page file has another name, find it with `grep -rln "areas/" src/control_center/web/src/pages`.

## What to change
1. **Areas.tsx.** A locked card shows its name, a lock symbol `🔒` with the words
   "Opens with your passkey" in the muted line instead of the counts, and still links to its
   Area page. Unlocked cards do not change.
2. **Area page (`AreaDetail.tsx`).** Pass `unlockPath={`/areas/${slug}`}` to its `QueryState`.
3. **Note page (`NoteView.tsx`).** When the note's class in the URL is `restricted`, pass
   `unlockPath={`/notes/restricted/${rel}`}` to its `QueryState` (build `rel` the same way the
   page already does for its query).
4. **Areas.test.tsx.** Add 2 tests: a locked card shows "Opens with your passkey" and no counts;
   an unlocked card shows counts as before. Fixture cards need `locked: false` or `true`.
Use only existing class names and components. Words on screen are short and in sentence case.
