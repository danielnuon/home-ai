# Review checklist for the local planner

- Test the public path end-to-end with fixed synthetic inputs.
- Prove both wrong and right inputs produce the expected results.
- Use the pending state for eligible tasks. The queued event records when they arrived.
- Test one-shot iterable inputs with a single iterator across several paths so a second path is not silently missed.
- Never use real services or secrets in tests. Use temporary files for test data.
- Preserve unrelated changes and existing assertions. Do not weaken tests.
- Changes to protected paths need a special independent review and must be left out of automatic plans.
