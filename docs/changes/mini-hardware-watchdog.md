# The watchdog reads the Mac mini's usage

- Each tick the watchdog takes one sample of the whole Mac: processor, graphics, memory, swap and
  disk. It runs three fixed system tools with a one second limit each, and never lists processes.
- A sensor that fails is left out. It can't stop or change the watchdog's safety checks.
- "Serious minutes today" counts the watchdog's real interval. It counted 30 seconds for each
  20 second reading, so the figure was half again too high.
