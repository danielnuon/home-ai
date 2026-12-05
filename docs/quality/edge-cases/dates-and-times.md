---
id: POLICY-0003
title: "Edge-case catalog: Dates and times"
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

# Dates and times

The Owner's time zone is America/Los_Angeles (`aiplatform.operations.schedule.TZ`). Stored
timestamps are UTC ISO strings, some with a time part and `Z`, some date-only.

| # | Case | Why |
| --- | --- | --- |
| D1 | Month arithmetic across December into January, and the day count of December (31) | Recurrence gave December 28 days [PR 78, c1c] |
| D2 | Day 29, 30 and 31 of a month carried into a shorter month (Jan 31 + 1 month) | Clamp to the month's last day, never overflow into the next month |
| D3 | February 29 in a leap year (2028) and February in a non-leap year (2027) | Leap-year rule; 2100 is not a leap year |
| D4 | Yearly rule anchored on Feb 29 in a non-leap year | Must land on Feb 28 (or as the spec says), not Mar 1 |
| D5 | UTC instant whose local date differs (07:00 UTC is 23:00 the previous day in winter) | Daily brief date [PR 83] |
| D6 | DST start (2026-03-08, 2027-03-14): 02:30 local does not exist | A job at a missing time runs once, at the next valid minute |
| D7 | DST end (2026-11-01, 2027-11-07): 01:30 local happens twice | A job runs once, not twice (`fold=0`) |
| D8 | A day that is 23 or 25 hours long | "Tomorrow" is a calendar day, not +24 h |
| D9 | Quiet hours that cross midnight (22:00 to 06:00): 21:59, 22:00, 05:59, 06:00 | Boundaries are start-inclusive, end-exclusive unless the spec says otherwise |
| D10 | Date-only strings next to date-time strings (`2026-12-05` and `2026-12-05T00:00:00Z`) | Compare dates, not strings of different shapes [brief.py] |
| D11 | Nth weekday that does not exist (5th Sunday) and the first Sunday of a month | Restore drill, nth rules [schedule.py] |
| D12 | Range ends: an item due exactly today, exactly at the look-ahead limit, one day past it | Off-by-one in look-ahead windows [brief.py LOOKAHEAD_DAYS] |

Oracles: `calendar.monthrange`, `calendar.isleap`, `datetime` with `zoneinfo.ZoneInfo`.
Properties: adding N months then reading the month gives (start + N) mod 12; a result date is
always a valid date; converting local to UTC and back gives the same wall time except in D6.
