---
id: DESIGN-0003
title: "Specification index"
type: design
status: approved
owner_role: KNW-1
approver: owner
created: 2026-12-17
last_reviewed: 2026-12-17
review_cadence_days: 90
risk_class: R1
work_item: null
supersedes: []
covers: [docs/spec/**]
data_class: public
---

# Specification

- [build-spec-v2.md](build-spec-v2.md): the normative spec since the lean pivot (decision 251,
  2026-12-17), including the parallel burst lane (decision 256).
- [pivot-plan.md](pivot-plan.md): which modules are kept, refactored, frozen or dropped, and the
  order of the work.

These are public copies of the project's private spec folder, with personal details left out.

**References to v1.** v2 often says "as v1 §X". The v1 spec is a large private document that
mixes design with personal detail, so it isn't published. For a component v2 keeps, the code in
`src/`, its tests and [ARCHITECTURE.md](../../ARCHITECTURE.md) describe what was built. If you
need a v1 section to make a change, ask the Owner for an excerpt.

The current build state is in [../STATUS.md](../STATUS.md).
