# The move command, recorded notes and filing (2026-12-31)

- `python -m aiplatform.vault.migration_run` works from start to end: a dry run that writes nothing,
  and `--apply` at the desk with sudo (mg4b, mg4). It has not run on the Mac or on real records. The
  conditions before the real run stay as they were: a checked backup of the vault, the tool server
  stopped, and the dry run read by the Owner.
- When the move stops halfway, `--apply` can be run again. If notes from the earlier run differ from
  the records by then, it writes nothing and says how many. They are old copies when a record changed
  in between. They can also hold the Owner's own edits, when a finished move was undone by removing
  the marker. `--apply --set-aside` moves them to `internal/stopped-move-<time>/` in the vault and
  goes on. It deletes nothing, and Brain doesn't show that folder.
- Known limit: a note cut off by a power cut or a kill in the middle of its write can't be recognized
  as a copy. If its record is also renamed or deleted before the next run, the cut-off note stays in
  the vault without a word.
- Every new note the vault service writes (quick notes, drafts and ideas) goes through the change
  journal, so it can be undone (uc4). Without `_system` in the vault nothing can be written; the
  installer makes that folder.
- Filing a quick note is planned as two edits that undo can take back (fc1c). Brain has no button
  for it yet.
