# Parts of the Mac mini's usage readings

- `src/aiplatform/operations/mini_usage.py` works out the processor and memory figures from two
  readings. Nothing calls it yet.
- System shows pressure and swap as "not measured yet" when the watchdog has no figure, where it
  used to say "Normal" and "0 GB". It also gives the watchdog's real interval, 20 seconds.
- The style sheet for the hardware card is in; the card itself is not built yet.
- The quality brake has a test that only the newest 30 known-bug results count.
