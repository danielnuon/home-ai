---
id: w4-weekly-job-tests
kind: tests
priority: 31
depends_on: [w3-weekly-job]
allowed_paths:
  - tests/aiplatform/test_personal_weekly_job.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_weekly_job.py
  - ruff check tests/aiplatform/test_personal_weekly_job.py
  - ruff format --check tests/aiplatform/test_personal_weekly_job.py
---
# Test the weekly review job and its runner

## Goal
`src/aiplatform/personal/brief_job.py` now has `write_weekly` and `run_weekly`, `recent`
reads weekly files too, and `src/aiplatform/operations/runners.py` has the `weekly-review`
runner (spec 20.13). Write their tests in a new file. Change no other file.

## How to work
- Read `write_weekly`, `run_weekly` and `recent` in `brief_job.py`, `weekly_review_runner`
  and `Paths` in `runners.py`, and lines 1-35 of `tests/aiplatform/test_operations_brief.py`
  for the setup pattern. Nothing else.
- About 8 short tests, then run pytest.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`, and read what is
  left with `ruff check --output-format concise`.

## Do
Create `tests/aiplatform/test_personal_weekly_job.py` (one-line module docstring naming spec
20.13, plain functions with `-> None` and one-line docstrings). Make a `personal.db` with
`sqlite3.connect(tmp_path / "personal.db")`, `migrate(conn)`, one principal
(`INSERT INTO principals VALUES ('me', 'Me', 'self', NULL)`), commit and close.

Cover:
- `run_weekly(date(2026, 12, 13), db=..., folder=tmp_path / "briefs")` writes
  `weekly-2026-12-13.json` and `.md`; the JSON has `kind == "weekly"`,
  `id == "weekly-2026-12-13"` and a `summary` equal to the returned text after
  `"weekly review for 2026-12-13: "`.
- Both files have mode `0o640` (`os.stat(p).st_mode & 0o777`).
- The Markdown starts with `"# Weekly review, 2026-12-13\n"`.
- A missing `personal.db` still writes a review with every section empty
  (`"0 stale cases, 0 renewals, 0 leads, 0 rules to confirm"`), and does not create the db.
- An open case updated 20 days earlier (insert with explicit columns: id, domain 'legal',
  principal 'me', title 'Old case', status 'open', source 'owner', created and updated
  `"2026-11-23T09:00:00Z"`) shows up: summary starts with `"1 stale case"`.
- `recent(folder)` after a daily file `daily-2026-12-14.json` (write it with
  `{"id": "daily-2026-12-14", "kind": "daily", "date": "2026-12-14", "summary": "s", "items": []}`)
  and the weekly one returns the daily first, then the weekly (newest date first).
- `built_runners(Paths(audit_log=tmp_path / "a.jsonl", data_root=tmp_path,
  personal_db=..., brief_dir=...))["weekly-review"]` run with
  `RunContext(job=JOB, started=datetime(2026, 12, 14, 2, 0, tzinfo=UTC), deadline=None)`,
  where `JOB` is the `weekly-review` job from `load_schedule(CONFIG)` as in the existing test
  file, returns text containing `"2026-12-13"` (18:00 on Sunday in Los Angeles is 02:00 UTC
  Monday).

## Do not
Change any file other than the new test file.

## Done when
Every command under `checks` passes.
