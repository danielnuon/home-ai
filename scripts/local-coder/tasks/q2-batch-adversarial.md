---
id: q2-batch-adversarial
kind: test
priority: 48
allowed_paths:
  - tests/aiplatform/test_approval_gate_batch_tamper.py
checks:
  - python -m pytest -q tests/aiplatform/test_approval_gate_batch_tamper.py tests/aiplatform/test_approval_gate_followups.py
  - ruff check tests/aiplatform/test_approval_gate_batch_tamper.py
  - ruff format --check tests/aiplatform/test_approval_gate_batch_tamper.py
---
# Tamper tests for batch approval cards

## Goal
Adversarial tests for `Gate.request_batch`, `Gate.decide_batch` and redeeming batch tokens
(spec 11.6, decision 246), in a new file `tests/aiplatform/test_approval_gate_batch_tamper.py`.
Tests only: change no source file.

## How to work
- Read only: `sed -n '1,60p' tests/aiplatform/test_approval_gate_followups.py` (the fixture and
  `send` helper) and `grep -n "def request_batch\|def decide_batch\|def batch\|def redeem\|def undo" src/aiplatform/approval_gate/gate.py`.
  Do not read the rest of `gate.py`.
- Copy the `world` fixture, `PAT`, `SAM`, `send` and `code` helpers verbatim from that file into
  yours (do not import them from it).
- After `decide_batch`, advance `world.clock.now += 9` before any redeem (the undo hold).
- Every test needs a one-line docstring. Finish with `ruff format` and `ruff check --fix`.

## Do
Tests (about 8), each asserting `GateError` and, where it applies, that the other items are
unchanged:
1. A token approved for item 1 cannot redeem item 2's action (with item 2's id or item 1's id).
2. A denied (unticked) item's id cannot be redeemed with any approved item's token.
3. A batch token is single use: the second redeem of the same item fails with "already used".
4. After `world.gate.undo(item_id, BRAIN)` inside 8 seconds, that item's token fails and the item
   is pending again; the other approved item still redeems.
5. `decide_batch` on a stopped workspace's batch still decides (deciding is allowed), but
   `request_batch` while `world.gate.stop("personal", BRAIN)` is in force raises "stopped" and
   records nothing.
6. Approving the same batch twice: the second `decide_batch` raises "already decided".
7. After 2 hours and 1 second (`world.clock.now += 7201`), `decide_batch` raises and every item's
   status is `expired`.
8. A batch whose second item names principal `mom` while its card principal is `owner` is
   refused whole and `world.gate.approvals.pending()` is `[]`.

## Do not
Change any source file or `test_approval_gate_followups.py`.

## Done when
Every command under `checks` passes.
