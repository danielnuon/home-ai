# Rules for repairing and splitting failed queue jobs

Built by the local model, tasks dh1a to dh1h. Five modules in `scripts/local-coder/` work out what
may happen to a queue task that failed: `repair_chain` follows fixes and splits back to the original
task and applies one shared budget, `repair_events` rebuilds that budget from the event log,
`repair_split` refuses a split that would leave tasks waiting for each other, `repair_causes` names
the kind of failure and `repair_feedback` says what a retry is told. Nothing calls them yet, so the
queue behaves as before.
