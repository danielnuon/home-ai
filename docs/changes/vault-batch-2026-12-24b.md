# Reminders, notes for the chat lead and small vault fixes

- `aivault/extras.py` finds stale tasks and warranty dates for the brief, without the locked areas
  (nd1). `pipeline_engine/lead_notes.py` holds read-only note tools for the chat lead: public and
  internal notes only, never a passkey proof (cn1, cn1b). Neither is connected yet.
- A list under a front matter key the vault reads is refused, also without spaces before the dash;
  before, its value was silently skipped (vn1).
- A caller of a busy service gets the first error back when the socket fails twice (ip9, tests ip5t).
- The mock vault lists where a capture can go, like the real one (vc16).
