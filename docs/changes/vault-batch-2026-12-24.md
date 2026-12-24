# Vault, job folder and file modes

- The installer makes `/var/aiplatform/job-requests` (jb4), where jobs started in Brain will wait
  for the local queue. Nothing writes there yet. It needs one run of the installer.
- The local agent's tasks keep each file's mode, so a script no longer loses its executable bit (sm1).
- The vault move keeps the old columns as lines in each note (mg2). Once the move has happened, the
  records tool refuses to write the moved tables and marks reads as a frozen copy (mg6).
- Not connected yet: the list of recent captures and drafts (nl1), the brief's side of reminders and
  warranty dates (nd3), and the local git history of the notes (vh1).
