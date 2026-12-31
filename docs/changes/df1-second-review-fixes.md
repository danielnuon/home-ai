# Before the factory starts: three faults found in review

- A merge that GitHub refuses for certain no longer keeps every later task from merging. After any
  other failed answer the pass still stops until main has been checked.
- Each test a reviewer writes now runs in a sandbox and a file of its own, so two good tests can't
  break each other. When one fails, the task that fixes the branch is told its name.
- A sandbox that never starts counts as trouble with the machine, not as a failed test.
