# Vault: history, reminders, search and jobs (2026-12-31)

- The vault service saves the notes' history every 15 minutes (vh2). It is a local history, not a
  backup: a deleted note stays in it.
- The scheduler can ask for reminders and warranty dates with `brief.extras` (nd2). The daily brief
  can read the answer (nd3) but doesn't show it yet (nd4).
- The daily brief and weekly review read cases, obligations and leads from the vault once the
  move's marker exists (bv5). Before the move nothing changes.
- Brain can search notes with `brain.search` (vq1), up to 20 public and 20 internal matches, with
  restricted areas left out before the limit. Brain's Search page doesn't use it yet (vq2, vq3).
- Brain can hand a draft, triage or summary job to the queue (jb5) and the queue can check and take
  it (jb2). The queue doesn't collect them on its passes yet (jb3).
- A change to several notes is also put back when a note's name turns unsafe while it is written.
