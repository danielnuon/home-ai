# Factory Comparison: Operator and Judge Guide

Explains how the operator scores a completed comparison and how the blinded
judge (reviewer) evaluates it. See build-spec-v2.md §9.3.6.

## Operator and Reviewer Roles

Before results, the operator runs `assign_arms` to split twenty slice IDs
into two arms of ten (lean and lifecycle) using a private seed, then calls
`audit_keys` with the same seed to produce a separate shuffled mapping from
neutral labels (`case-01` through `case-20`) to the original IDs. This
mapping is never shared with the reviewer.

The operator collects every attempt for each slice — including failures — and
supplies matching private working records. Completeness is checked
independently: every task ID must appear in exactly its expected number of
attempts with no duplicates or gaps. The reviewer sees only neutral case
labels and review material. Names, timing, arm assignment, and the private
seed are never visible.

## Snapshot Fields

- findings.case-01.blocking (int): blocking findings
- findings.case-01.fixes (int): review fixes needed
- findings.case-01.survived (int): mutants surviving
- costs.<id>.model_s (float): model seconds
- costs.<id>.wall_s (float): wall seconds
- lean.blocking (int): lean blocking sum
- lean.model_s (float): lean model seconds
- lifecycle.blocking (int): lifecycle blocking sum
- lifecycle.model_s (float): lifecycle model seconds
- keep_lifecycle (bool): decision flag

Example synthetic row — not real data:

    "case-05": {"blocking": 2, "fixes": 1, "survived": 0}

## Running the Report

Activate the local-coder venv and invoke the report script on one private
UTF-8 JSON file:

    scripts/local-coder/comparison_report.py snapshot.json

The JSON file must not exceed 262 144 bytes. The script refuses on ambiguity,
duplicate IDs, or gaps in the attempt records.

## Decision Rule

`keep_lifecycle` is `False` only when both hold:
1. `lifecycle.blocking >= lean.blocking` (equality included), and
2. `lifecycle.model_s > 2 * lean.model_s`.
Otherwise `keep_lifecycle` is `True`.

## Independent Live Evidence

The report validates data integrity and computes aggregate scores.
Independent live evidence is still required to verify mutation engine,
review tooling, and gate checks behaved as expected during the actual run.
