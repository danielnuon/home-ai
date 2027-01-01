# The Mac mini's own readings in Brain

- System has a hardware card, and Jobs a compact one that opens System: processor, graphics,
  memory, swap, free disk, pressure and heat, each from one sample with its time.
- A missing reading is a dash, never a guess. A sample older than 90 seconds is hidden.
- Brain looks at the sample's time every 10 seconds and tells open pages when it changes.
- The watchdog doesn't take the sample yet, so both cards say "Hardware readings unavailable".
  That change follows in its own pull request.
