# The ten old requests for the planner replay

`config/factory/planner_replays.json` holds ten finished tasks as plain requests, each with the old commit to start from. The local planner will plan them again to measure stage F3. Nothing reads the file yet.

All ten old tasks passed at the first attempt, so the planner needs 8 of 10. The rule did not look at attempts. But it left out tasks whose old spec was already in the repository, and three of those (`rfv1`, `rfg2`, `rfi1`) had needed a second attempt. Of the 31 finished tasks of this kind since 2026-12-19, 28 passed at the first attempt (90%). With 9 of 10 as the old rate the bar would still be 8.
