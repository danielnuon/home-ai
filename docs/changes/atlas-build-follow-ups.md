# Atlas looks things up when you ask more about the build

Tried on the real model, Atlas made up why a task had failed, because a follow-up question no longer
saw what the build report had shown.

- What `pipeline.status` showed for the last reply stays in view for the next question
  (`lead_loop.FOLLOW_UP_TOOLS`). No other tool's results do: outside text must not reach a turn that
  didn't ask for it. It is gone after ten minutes, when the answer was stopped, or when the thread's
  lead may not use the tool.
- Lists open with a sentence on how many tasks there are in all and which are listed. The numbers are
  the queue's own (`build_counts`), because the export has room for 600 tasks. Stuck work and work to
  check come newest first, and ages are given in words.
- A task on hold says so before its last note, and an unknown id gets an answer in words.
