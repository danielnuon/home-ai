# The weekly report, kept originals and agent measurements

- The weekly queue report says how many known bugs the newest reviewer model caught (`wn4` to
  `wn6`). Conflicting results withhold the rate, and keep automatic merges off. They don't
  age out: one conflict counts until the reviewer model changes, or until someone removes the wrong
  line from `seeded-reviews.jsonl`.
- The queue writes its files through a fresh, private file in the same folder, so a planted link
  can't redirect a write.
- Before a retry, the sandbox's copy of the original files skips links and never replaces a copy
  (`mac2`).
- The offline comparison of agent counts accepts short dips in work, and its swap limit is 256 MB
  (`ac2zf`, `ac2zg`).
