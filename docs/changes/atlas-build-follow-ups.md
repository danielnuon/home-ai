# Atlas looks things up when you ask more about the build

Tried on the real model, Atlas made up why a task had failed, because a follow-up question no longer
saw what the build report had shown.

- What `pipeline.status` showed for the last reply stays in view for the next question
  (`lead_loop.FOLLOW_UP_TOOLS`). No other tool's results do: outside text must not reach a turn that
  didn't ask for it.
- Lists say how many tasks there are and how many are listed, and stuck work comes newest first.
- A task on hold says that it didn't fail, and an unknown id gets an answer in words.
