# Deciding how to undo a bad factory merge

Three small modules decide what an automatic undo may do when main turns red. Nothing calls them
yet; the part that talks to GitHub follows in its own change, and the factory stays off.

- `recovery_plan.py` finds the factory's merges since the last green commit. It proposes an undo only
  when every commit in between is one of them, and otherwise pauses.
- `recovery_step.py` names the next step for an undo: propose, wait, merge, record or ask the Owner.
- `recovery_ledger.py` marks the undone merges in a copy of the ledger, or refuses the whole list.

More tests also cover the approval evidence: a verdict on a changed task, an approval without its
test result, the limits on a reviewer's tests, and the command that starts them.
