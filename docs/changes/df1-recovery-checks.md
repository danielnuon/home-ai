# Proof before the factory merges on a local review

A local review that writes its own tests now has those tests run on the exact commit, in a fresh
container without network, before the review can approve a work item. The queue stores only the
count and whether all passed. A failed test turns the approval into a change request, a missing or
stale result withdraws it, and the integrator checks the same evidence again before it merges.

During an unattended pass the integrator stops after one merge, or after a reply it can't be sure
of, so main's checks run before the next merge. The factory stays off until the Owner turns it on.

The reviewer's instructions now say which test shape can run. Advisory reviews that were cut short
still count as advice, but can't approve a work item. Tests also rehearse ten low-risk merges, a
refused broken branch and a proposed rollback, all with made-up data; none of that is a live trial.
