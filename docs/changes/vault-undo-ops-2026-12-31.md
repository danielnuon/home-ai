# Vault: undo, forget and show a change (2026-12-31)

- `brain.undo` and `brain.forget` (uc5): Brain can take back a recorded change to notes, or remove
  its record with the text in it. A change to restricted notes needs the passkey. Both leave an
  audit line with the change's id. No job and no model tool may use them.
- `brain.change` (uc8): one change with each note's text before, after and today. A change that the
  list shows without paths, because its note is or was in a restricted area, needs the passkey too,
  and so does one too old for the list. The same holds for forgetting such a change.
- Forgetting a record can make the path of an older change to that note visible in the list again.
  The page should say so.
- No page uses these yet.
