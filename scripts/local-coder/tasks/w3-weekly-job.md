---
id: w3-weekly-job
kind: boilerplate
priority: 30
allowed_paths:
  - src/aiplatform/personal/brief_job.py
  - src/aiplatform/operations/runners.py
checks:
  - python -m pytest -q tests/aiplatform/test_operations_brief.py tests/aiplatform/test_personal_brief_job.py
  - ruff check src/aiplatform/personal/brief_job.py src/aiplatform/operations/runners.py
  - ruff format --check src/aiplatform/personal/brief_job.py src/aiplatform/operations/runners.py
  - mypy src/aiplatform/personal/brief_job.py src/aiplatform/operations/runners.py
---
# File the weekly review on Sundays at 18:00

## Goal
`config/schedule.yaml` already has a `weekly-review` job (Sunday 18:00, spec 20.13), but no
runner does it. `src/aiplatform/personal/weekly.py` has `collect_weekly`, `render_weekly` and
`weekly_summary`. Add the weekly twin of the daily brief job, and wire it as the runner.
Tests come in a later task.

## How to work
- Read `src/aiplatform/personal/brief_job.py` in full, lines 1-60 and 100-130 of
  `src/aiplatform/operations/runners.py`, and only the signatures and the `WeeklyReview`
  class in `src/aiplatform/personal/weekly.py` (`grep -n "def \|class " ...`).
- Copy the daily code's pattern; do not refactor it. Run the checks after each step.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`, and read what is
  left with `ruff check --output-format concise`.

## Do
1. In `brief_job.py` add, after `write_brief`, `write_weekly(review: WeeklyReview, folder: Path)
   -> Path`. It is the same as `write_brief`, but the files are `weekly-<date>.json` and
   `weekly-<date>.md`. The JSON is `{"id": f"weekly-{review.date}", "kind": "weekly", "date":
   review.date, "summary": weekly_summary(review), "items": [], "review": asdict(review)}` and
   the Markdown is `render_weekly(review)`. Keep the same 0o640 temp-file-then-replace writing.
   Google-style docstring with Args and Returns, as `write_brief` has.
2. After `run_daily` add `run_weekly(today: dt.date, *, db: Path = DEFAULT_PATH,
   folder: Path = BRIEF_DIR) -> str`. It opens the store with `open_read_only`, calls
   `collect_weekly(records, today)`, closes the connection in `finally`, calls `write_weekly`
   and returns `f"weekly review for {review.date}: {weekly_summary(review)}"`.
3. In `recent`, read both kinds: replace the single glob with
   `sorted([*folder.glob("daily-*.json"), *folder.glob("weekly-*.json")], key=lambda p: p.name.split("-", 1)[1], reverse=True)`
   so files sort newest date first, whatever their kind. Nothing else in `recent` changes.
4. In `runners.py` add `weekly_review_runner(paths: Paths) -> Runner`, a copy of
   `daily_brief_runner` that calls `brief_job.run_weekly(today, db=paths.personal_db,
   folder=paths.brief_dir)`, with the docstring
   `"""Collect and file the weekly review from ``personal.db`` (20.13; Sunday 18:00)."""`.
   Add `"weekly-review": weekly_review_runner(paths),` to `built_runners` after
   `"daily-brief"`.
5. Update `brief_job.py`'s module docstring first paragraph to say it files the daily brief
   and the weekly review.

## Do not
Change `run_daily`, `write_brief`, `open_read_only`, any other runner, `weekly.py`, the
schedule or any test.

## Done when
Every command under `checks` passes (the existing tests must still pass).
