# Home AI handoff for Claude

@AGENTS.md

Use the Mac mini queue for implementation **and review corrections**. Give each finding
a bounded follow-up task with a regression check. Keep the original task open and review
the returned patch independently. Split repeated failures into smaller jobs. Codex and Claude are interchangeable: either
one may take design, security-sensitive implementation and final review. Claim the work in
the private handoff first so the two don't collide.

On the Mac, read `../HANDOFF.md` and `../queue/STATUS.md` first. Check existing work and
PRs before submitting anything. Update the private handoff with job ids and verification
results before switching sessions. Follow [review and rework](scripts/local-coder/README.md#review-and-rework).
