# The move command, recorded notes and filing (2026-12-31)

- `python -m aiplatform.vault.migration_run` works from start to end: a dry run that writes nothing,
  and `--apply` at the desk with sudo (mg4b, mg4). It has not run on the Mac or on real records. The
  conditions before the real run stay as they were: a checked backup of the vault, the tool server
  stopped, and the dry run read by the Owner.
- Every new note the vault service writes (quick notes, drafts and ideas) goes through the change
  journal, so it can be undone (uc4). Without `_system` in the vault nothing can be written; the
  installer makes that folder.
- Filing a quick note is planned as two edits that undo can take back (fc1c). Brain has no button
  for it yet.
