# Vault: list of recent changes (2026-12-31)

- `brain.changes` (uc5a): Brain can ask for the newest 1 to 50 changes to public and internal notes,
  with which notes were touched and how, never their text. Changes to restricted notes are not
  listed. A change to a note of a restricted area that sits in another folder is listed with
  empty paths, and so are the older changes to that note, also from before a move.
  Only Brain may ask. No page uses it yet; undo and forget (uc5) come next.
- The move command asks a tool server that doesn't answer three times before it counts as stopped
  (mg7).
- The Phase 2 acceptance run says which test note to delete when it stops and leaves one (pa3).
