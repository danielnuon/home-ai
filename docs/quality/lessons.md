# Review checklist for the local planner

- Test the public path end-to-end with fixed synthetic inputs
- Prove both wrong and right inputs produce the expected results
- Use genuine `pending` state, not a `queued` event, for eligible tasks
- Check one-shot iterables twice with different items to catch one-time consumption bugs
- Never use real services or secrets in tests; use temporary files for test data
- Preserve unrelated changes and existing assertions; do not weaken tests
- Respect protected paths listed in the spec; the factory and its configs are off-limits
