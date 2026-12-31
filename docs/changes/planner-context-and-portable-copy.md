# What the local planner may read, and a copy command that also runs on macOS

- `planner_topics.py` picks at most three source folders from words in the approved requirements. The
  folders come from a fixed table, so the words can never form a path. It is a hint for the search,
  not an access rule.
- `plan_context.py` adds the code map, a task template and the review lessons to the architect's
  prompt, each only when the whole prompt still fits the budget. Nothing calls either module yet.
- `docs/quality/lessons.md` holds the review lessons the planner is given.
- The code map shows a source file that is nested too deeply as "(does not parse)" instead of failing.
- The sandbox keeps the original files with plain `mkdir` and `cp`, because macOS has no
  `cp --parents`. Four vault tests now pass on macOS too: they turn off its own full disk sync, which
  has a test of its own.
