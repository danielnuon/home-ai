---
id: c6a-brief-job-tests
kind: tests
allowed_paths:
  - tests/aiplatform/test_personal_brief_job.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_brief_job.py
  - ruff check tests/aiplatform/test_personal_brief_job.py
  - ruff format --check tests/aiplatform/test_personal_brief_job.py
---
# Test the daily brief job's file step

## Goal
Write `tests/aiplatform/test_personal_brief_job.py` for `src/aiplatform/personal/brief_job.py`
and the two helpers it uses from `src/aiplatform/personal/brief_render.py` (`plain_lines`,
`summary`). Do not change any source file.

## How to work
- Read only `src/aiplatform/personal/brief_job.py`, the part of
  `src/aiplatform/personal/brief_render.py` from `SECTIONS` to the end, and the dataclasses at
  the top of `src/aiplatform/personal/brief.py` (`Item`, `Group`, `Brief`). Nothing else.
- Write the file in two or three parts, running pytest after each.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`, and read what is
  left with `ruff check --output-format concise`.

## Do
One-line module docstring naming spec 20.13. Plain test functions with `-> None` and one-line
docstrings; use pytest's `tmp_path`. Start the file with these helpers, verbatim:

```python
import datetime as dt
import json
import sqlite3
from pathlib import Path

import pytest

from aiplatform.personal import brief_job
from aiplatform.personal.brief import Brief, Group, Item
from aiplatform.personal.brief_render import plain_lines, render, summary
from aiplatform.personal.store import Records, migrate

TODAY = dt.date(2026, 12, 5)


def make_db(path: Path) -> None:
    """Create personal.db at ``path`` with principal Me and one case due today."""
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    migrate(conn)
    records = Records(conn)
    records.insert(
        "principals", {"id": "me", "display_name": "Me", "relationship": "self"}, actor="t"
    )
    records.insert(
        "cases",
        {
            "domain": "legal",
            "principal": "me",
            "status": "open",
            "title": "File the form",
            "due": "2026-12-05T00:00:00Z",
            "source": "owner",
            "created": "2026-11-01T00:00:00Z",
            "updated": "2026-11-01T00:00:00Z",
        },
        actor="t",
    )
    conn.commit()
    conn.close()


def full_brief() -> Brief:
    """A brief for Mom with one item in every section, plus one approval, thread and held item."""
    mom = Group(
        "mom",
        "Mom",
        agenda=(Item("Dentist", "2026-12-05T09:30:00", "ev1"),),
        due_cases=(Item("Renew  ID\ncard", "2026-12-05T00:00:00Z", "c1"),),
        obligations=(Item("Refill", "2026-12-09", "o1"),),
        bills=(Item("Water bill", "2026-12-20", "b1", "finance"),),
        nudges=(Item("Reply to Ann", None, "c2"),),
    )
    return Brief(
        "2026-12-05",
        False,
        (mom,),
        approvals=(Item("Pay the plumber", None, "AP-1"),),
        threads=(Item("Fix the gutter", None, "T-1"),),
        held=(Item("Late email", "2026-12-04T23:10:00Z", "m1"),),
    )
```

Then these tests (about ten):

1. `plain_lines(Brief("2026-12-05", False, ()))` is `[]` and its `summary` is `"Nothing due"`.
2. `plain_lines(full_brief())` equals exactly:
   `["Mom · Agenda: Dentist (2026-12-05)", "Mom · Due: Renew ID card (2026-12-05)",
   "Mom · Bill: Water bill (2026-12-20)", "Mom · Next 7 days: Refill (2026-12-09)",
   "Mom · Waiting on you: Reply to Ann", "Approval: Pay the plumber", "Thread: Fix the gutter",
   "Held: Late email (2026-12-04)"]` (note the order: agenda, due, bill, next 7 days, waiting).
3. `summary(full_brief())` is `"1 due · 1 bill · 1 event · 1 coming up · 1 waiting · 1 approval"`.
4. Plurals: a brief with one group holding two `due_cases`, two `bills` and two `agenda` items
   and two approvals gives `"2 due · 2 bills · 2 events · 2 approvals"`.
5. `brief_job.write_brief(full_brief(), tmp_path / "briefs")` returns
   `tmp_path / "briefs" / "daily-2026-12-05.json"`; its JSON has `id` `"daily-2026-12-05"`,
   `kind` `"daily"`, `date`, `summary` and `items` equal to `summary(...)`/`plain_lines(...)`,
   and `brief["date"] == "2026-12-05"`; the `.md` file next to it equals `render(full_brief())`;
   no file in the folder ends in `.tmp`.
6. Permissions after `write_brief`: `stat().st_mode & 0o777` is `0o640` for both files and
   `0o750` for the folder.
7. `brief_job.run_daily(TODAY, db=tmp_path / "missing.db", folder=tmp_path / "b")` returns
   `"brief for 2026-12-05: Nothing due"`, and `tmp_path / "missing.db"` still does not exist.
8. With `make_db(tmp_path / "p.db")`, `run_daily(TODAY, db=..., folder=...)` returns
   `"brief for 2026-12-05: 1 due"`, and the database file's bytes are the same before and after.
9. `brief_job.open_read_only(path)` on a `make_db` file: `records.conn.execute("DELETE FROM
   cases")` raises `sqlite3.OperationalError` (use `pytest.raises`); close the connection after.
10. `brief_job.recent(folder, keep=2)` after writing three briefs for 2026-12-03, -04 and -05
    (build each with `Brief(date, False, ())` and `write_brief`) returns two dicts, dates
    `["2026-12-05", "2026-12-04"]`, each with exactly the keys
    `{"id", "kind", "date", "summary", "items"}`; a file `daily-2026-12-06.json` containing
    `"not json"` is skipped (still two results, newest `"2026-12-05"` after the bad file is
    skipped when `keep=3`); `recent(tmp_path / "none")` is `[]`.

## Do not
Change any other file. No third-party imports besides pytest.

## Done when
Every command under `checks` passes.
