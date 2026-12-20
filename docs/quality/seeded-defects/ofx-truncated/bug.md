---
id: TEST-PLAN-0003
title: "Regression check for ofx truncated"
type: test-plan
status: in-review
owner_role: QA-2
approver: owner
created: 2026-12-20
last_reviewed: 2026-12-20
review_cadence_days: 90
risk_class: R1
work_item: null
supersedes: []
covers: [src/aiplatform/personal/finance_ofx.py, tests/aiplatform/test_personal_finance_ofx_b.py]
data_class: public
---

The OFX parser in finance_ofx.py had a regression where it silently accepted transaction blocks missing their closing `</STMTTRN>` tag. The parser counts `<STMTTRN>` opening tags and compares to successfully parsed blocks. When a block is left unclosed, the count mismatch should trigger a `StatementError`, but the check was removed. The input `<OFX><STMTTRN><DTPOSTED>20261101<TRNAMT>-1.00<NAME>A</STMTTRN><STMTTRN><DTPOSTED>20261102<TRNAMT>-2.00<NAME>B</OFX>` has one complete and one truncated block. The test `test_unclosed_transaction_block_refused` expects a `StatementError` with "not closed", but without validation the incomplete block is silently dropped.
