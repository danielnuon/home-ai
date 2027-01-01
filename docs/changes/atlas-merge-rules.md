# Work sent through Atlas waits for Claude or Codex

The queue gives work sent through Atlas one worker at most and lets other work go first. The queue
and the integrator each check that Claude or Codex approved the exact commit before it can merge. A
damaged line in the verdict file takes an earlier approval back. Nothing is sent through Atlas yet.
