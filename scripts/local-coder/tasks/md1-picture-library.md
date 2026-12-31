---
id: md1-picture-library
kind: feature
risk: R2
priority: 40
steps: 60
minutes: 45
data_class: public
depends_on: []
allowed_paths:
  - src/aiplatform/inference/image_jobs.py
  - tests/aiplatform/test_md1_picture_library.py
checks:
  - python -m pytest -q tests/aiplatform/test_md1_picture_library.py tests/aiplatform/test_image_jobs.py tests/aiplatform/test_image_queue_list.py
  - ruff check src/aiplatform/inference/image_jobs.py tests/aiplatform/test_md1_picture_library.py
  - ruff format --check src/aiplatform/inference/image_jobs.py tests/aiplatform/test_md1_picture_library.py
  - mypy --follow-imports=silent src/aiplatform/inference/image_jobs.py
  - pydoclint src/aiplatform/inference/image_jobs.py
---
# Pictures: list, delete and put back in the job table

## Goal
Brain's Media page needs the finished pictures with their words, and a 30-day "Recently deleted". No database with this table exists anywhere yet, so there is nothing to migrate.

1. In `SCHEMA` add `deleted REAL` after `finished REAL` (a comma before it).
2. Below `SEED_MAX` add `WEEK_S = 7 * 86_400` and `KEEP_DELETED_S = 30 * 86_400`, each with a one-line docstring below it.
3. Add these methods at the end of `ImageQueue`. All times come from `self.clock()`, called once per method. `jobs()` stays as it is: it must keep leaving the prompt out.
   - `library(self, limit: int = 200) -> dict[str, Any]` returns `{"queue", "failed", "pictures", "deleted", "total", "this_week"}`. The first four are lists of rows with exactly the keys `id, status, prompt, width, height, seed, requested_by, created, started, finished, deleted` (prompt, sizes, seed and requested_by come from `request_from_json(row["request_json"])`). `queue`: running rows first, then queued ones by `created, id` ascending. `failed`: status failed, not deleted, `finished >= now - WEEK_S`, newest finished first. `pictures`: status done, not deleted, newest finished first. `deleted`: rows with `deleted` set, newest deleted first. `failed`, `pictures` and `deleted` hold at most `limit` rows each, with `limit` clamped to 1 to 200; ties sort by `id` descending. `total` counts all done rows that aren't deleted, also those past the limit; `this_week` those of them with `finished >= now - WEEK_S`. Cancelled rows appear nowhere.
   - `delete(self, job_id: str) -> bool`: one UPDATE that sets `deleted` to now where the id matches, the status is done or failed and `deleted IS NULL`; True when a row changed.
   - `restore(self, job_id: str) -> bool`: one UPDATE that sets `deleted` to NULL where the id matches and `deleted IS NOT NULL`; True when a row changed.
   - `expired(self) -> list[str]`: ids with `deleted <= now - KEEP_DELETED_S`, oldest first. It changes nothing.
   - `forget(self, job_id: str) -> bool`: deletes the row where the id matches and `deleted <= now - KEEP_DELETED_S`; True when a row went.

Use `?` for every value in SQL.

## Tests
Create tests/aiplatform/test_md1_picture_library.py. Use `sqlite3.connect(":memory:", isolation_level=None)`, a clock you can set (`now = [1_000_000.0]`, `lambda: now[0]`), and move jobs with `enqueue`, `start`, `finish`, `cancel`.
- A running job comes before an older queued one; queued ones keep their order; a cancelled one is in no list.
- A row has exactly the listed keys, with the prompt, and seed None when none was given.
- `delete` on queued, running, cancelled, unknown and already deleted ids gives False and changes nothing; on done and failed it gives True and the row moves to `deleted`.
- `restore` puts a done row back in `pictures`; a second `restore` gives False.
- A failed row leaves `failed` one second after a week and is still there at exactly a week.
- With three done rows, `library(1)` gives one picture and `total` 3; `library(0)` gives one.
- `expired` is empty one second before 30 days and names the row at exactly 30 days; `forget` gives False before that and for a row that isn't deleted, and True after it.
- No row of `jobs()` has a `prompt` key.

## Read only these
- `sed -n 25,75p src/aiplatform/inference/image_jobs.py`
- `grep -n "    def jobs" -A45 src/aiplatform/inference/image_jobs.py`

## Boundaries
Change existing files in place with small replacements; never rewrite one you have only partly read. Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
