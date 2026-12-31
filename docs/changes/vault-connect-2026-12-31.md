# Vault: connecting the parts (2026-12-31)

- The queue takes the jobs the Owner starts in Brain on every pass (jb3), at most 20 waiting or
  running at once. To start them at once instead of within 15 minutes, run `install-queue.sh` again:
  its LaunchAgent now also watches Brain's job folder. Brain has no button for this yet.
- After the move, the daily brief shows the vault's reminders and the weekly review its warranty
  dates (nd4).
- Brain's vault client can search notes (vq2); the Search page follows in vq3.
- `python -m aiplatform.vault.acceptance` checks the running vault service (pa2).
- The migration command has its first two parts: starting the writer as the Owner, and checking that
  the tool server is stopped (mg4a).
