---
id: se6-plan-seeds
kind: feature
risk: R2
priority: 5
steps: 90
minutes: 60
data_class: public
depends_on: [se5-store-seed-result]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_se6_plan_seeds.py
checks:
  - python -m pytest -q tests/aiplatform/test_se6_plan_seeds.py tests/aiplatform/test_factory_contracts.py tests/aiplatform/test_lr7_plan_reviews.py tests/aiplatform/test_local_queue.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_se6_plan_seeds.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_se6_plan_seeds.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: give the reviewer known bugs each night

## Goal
While a reviewer model is loaded, scripts/local-coder/task_queue.py makes up to three seeded review tasks a day. With no reviewer loaded it does nothing. This file is protected: an independent reviewer reads every line.

1. `seed_git(repo: Path, index: Path, *args: str, stdin: str = "") -> str`: run `["git", "-C", str(repo), *args]` with `subprocess.run(..., input=stdin, capture_output=True, text=True, check=True, timeout=60)` and an environment that is `os.environ` plus `GIT_INDEX_FILE` (`index`), `GIT_AUTHOR_NAME` and `GIT_COMMITTER_NAME` "queue", `GIT_AUTHOR_EMAIL` and `GIT_COMMITTER_EMAIL` "queue@localhost", and `GIT_AUTHOR_DATE` and `GIT_COMMITTER_DATE` "2026-01-01T00:00:00Z". Return its stdout.
2. `Queue.add_seed_review(self, task_id: str, seed: seeded_review.Seed, model: str, day: datetime.date) -> None`:
   - In a `tempfile.TemporaryDirectory()`, `change = seeded_review.build(seed, "origin/main", functools.partial(seed_git, REPO, Path(folder) / "index"))`.
   - Write `seeded_review.review_text(task_id, change.base, seed.path)` to `tasks/<rid>.md`, where `rid = review_job.review_id(task_id)`. Create the record as `add_review` does: `new_task(rid, parse_front(spec), None)`, then `title=f"Review {task_id}"`, `depends_on=[]`, `reviews=task_id`, `review_sha=change.head`, `review_base=change.base`, `review_model=model`, `seed=seed.id`, `seed_day=day.isoformat()`, `seed_path=seed.path`, `seed_lines=list(change.lines)`. Save it with the event `queued`.
   - On `(OSError, ValueError, subprocess.SubprocessError)`: still save a record for `rid` with `job` "review", but with the state `cancelled`, the note `f"the known bug {seed.id} could not be built: {type(error).__name__}"` and the event `cancelled`. This stops a retry every minute. It writes no result.
3. `plan_seeds(q: Queue, loaded: list[str]) -> None`: `model = local_review.pick_reviewer(loaded, local_review.DEFAULT_CODER)`; return when None. `room` is `local_review.MAX_OPEN` minus the tasks with `job` "review" that are `pending` or `running`; return when it is below 1. Load `seeded_review.load_seeds(HERE.parent.parent)`, take `datetime.date.today()` (`# noqa: DTZ011`, the Mac's own day), and call `add_seed_review` for each pair from `seeded_review.due(...)`.
4. `plan_reviews`: call `plan_seeds(q, loaded)` just before it asks for `local_review.candidates`, in its own `try/except Exception` that only logs (`# noqa: BLE001`), so a broken seed never stops the other reviews.

There is no git in this sandbox. Edit existing files in place with small replacements; never rewrite a file you have only partly read.

## Tests
Create tests/aiplatform/test_se6_plan_seeds.py. Import the module as tests/aiplatform/test_lr7_plan_reviews.py does. Never run git, Docker or a model: monkeypatch `task_queue.seeded_review.build` and `load_seeds`, `task_queue.shim.loaded_models`, and `subprocess.run` for `seed_git` itself. Use four made-up seeds.
- A loaded reviewer: `plan_seeds` makes two tasks (`MAX_OPEN` is 2), both pending, public and eligible, with every field above. The third comes after one of them is `done`. A fourth call on the same day makes nothing.
- No spec file or title holds a seed's id or the word "seed".
- One open review of a branch leaves room for one. Two leave none, and `load_seeds` is not called.
- Only the coder's model loaded: nothing is made.
- `build` raising `ValueError` and `subprocess.CalledProcessError(1, "git")`: the record is `cancelled`, a second call does not build that seed again, and no results file appears.
- `load_seeds` raising inside `plan_reviews`: a waiting branch still gets its review task.
- `seed_git`: the command, `input`, `timeout` and each added environment variable; `CalledProcessError` is raised on.

## Read only these
- `sed -n '/    def add_review(/,/    def write_status(/p;/^def plan_reviews(/,/^def /p' scripts/local-coder/task_queue.py`
- `sed -n '/^import/,/^JOBS/p' scripts/local-coder/task_queue.py`
- `sed -n '/^class Seed/,/^def parse_seed/p;/^def due/,/^    """$/p' scripts/local-coder/seeded_review.py`
- `sed -n 1,40p tests/aiplatform/test_lr7_plan_reviews.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
