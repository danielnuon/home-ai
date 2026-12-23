---
id: lr7b-hide-reviews
kind: feature
risk: R1
priority: 1
steps: 60
minutes: 45
data_class: public
depends_on: [lr7a-add-review]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_lr7b_hide_reviews.py
checks:
  - python -m pytest -q tests/aiplatform/test_lr7b_hide_reviews.py tests/aiplatform/test_local_queue_metrics.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_lr7b_hide_reviews.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_lr7b_hide_reviews.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: keep reviews out of Brain's export

## Goal
In scripts/local-coder/task_queue.py, `export_view` leaves tasks whose `job` is "review" out of `tasks`, `counts` and `events`, and leaves out every event named `local_review`. Count the states of the tasks that stay. Brain shows nothing new. Never export `local_review`, `reviews`, `review_sha`, `review_base` or `review_model`. Change nothing else. This file is protected: an independent reviewer reads every line.

## Tests
Create tests/aiplatform/test_lr7b_hide_reviews.py. Import the module as tests/aiplatform/test_local_queue_scheduling.py does (its first 30 lines). Never run git, Docker or a model. Build a queue with a code task `a` that has a `local_review` with a finding whose `why` is "made-up finding", and a review task `rv-a` with `reviews`, `review_sha`, `review_base` and `review_model`. Save `rv-a` with the event `queued` and `a` with the event `local_review`.
- `export_view` as JSON text holds none of "rv-a", "local_review", "review_sha", "review_base", "review_model" and "made-up finding", but does hold `a`.
- Its counts leave out `rv-a`: with `a` in review and `rv-a` pending, there is no pending count.
- An event of `a` other than `local_review` stays.
- Without review tasks the view equals the one built before the change: compare `tasks`, `counts` and `events` with values written out in the test.

## Read only these
- `sed -n '/^def recent_events(/,/^def read_plain(/p;/^def export_view(/,/^def export_status(/p' scripts/local-coder/task_queue.py`
- `sed -n '/    def write_status(/,/^def id_list(/p' scripts/local-coder/task_queue.py`
- `sed -n 1,30p tests/aiplatform/test_local_queue_scheduling.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
