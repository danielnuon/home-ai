---
id: POLICY-0001
title: "Edge-case catalog (spec 8.9.6 rule 2, decision 227)"
type: policy
status: approved
owner_role: QA-2
approver: owner
created: 2026-12-05
last_reviewed: 2026-12-05
review_cadence_days: 90
risk_class: R1
work_item: null      # decision 227, R-63; built before the work-item system exists
supersedes: []
covers: [tests/**, scripts/local-coder/tasks/**]
data_class: internal
---

# Edge-case catalog (spec 8.9.6 rule 2, decision 227)

Tests written by a model tend to share the misreadings of code written by the same model: the
obligation recurrence passed its own 24 tests and still gave December 28 days. This catalog lists
the inputs that broke, or nearly broke, this build, so that every test spec and review checks them
on purpose.

## How to use it

- A task spec that tests real logic names the catalog files that apply and lists the entries to
  cover. For each entry that does not apply, the spec or `review.md` says why in one line.
- Where an invariant can be stated ("adding a month never lands in the wrong month"), the spec asks
  for a property-based test with Hypothesis, kept to `max_examples=200` or fewer so CI stays fast.
- Where the standard library already computes the answer (`calendar.monthrange`,
  `zoneinfo`, `decimal`), the spec asks for it as an oracle rather than hand-written expected
  values.
- The reviewer adds probe tests for entries the tests left out. A failing probe blocks the patch,
  and its input is added here.

## Files

| File | Covers |
| --- | --- |
| [dates-and-times.md](dates-and-times.md) | Month ends, leap years, year rollover, time zones, DST, quiet hours |
| [money.md](money.md) | Rounding, signs, parsing, redaction |
| [text-and-untrusted-input.md](text-and-untrusted-input.md) | Empty and hostile text, Markdown, Unicode, email injection |
| [collections.md](collections.md) | Empty, one and many; ties; limits |
| [files-and-state.md](files-and-state.md) | Missing and corrupt files, atomic writes, permissions, caches |

Add an entry whenever a bug, a review fix or a failing probe shows a new shape. Give the source in
brackets (PR, spec id or file).
