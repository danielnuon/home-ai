---
id: wk1-worker-number
kind: feature
risk: R2
priority: 3
steps: 80
minutes: 45
data_class: public
depends_on: [su1-self-update]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_queue_worker_number.py
checks:
  - python -m pytest -q tests/aiplatform/test_queue_worker_number.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_local_queue_scheduling.py tests/aiplatform/test_local_queue_metrics.py tests/aiplatform/test_queue_occupancy_log.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_queue_worker_number.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_queue_worker_number.py
---
# Queue: record which worker has each running task

## Goal
Brain shows one agent for each queue worker (decision 264): Bedrock for worker 1, Mantle for worker
2. The queue does not record which worker runs a task. Give every claim the lowest free worker
number, keep it for the whole attempt, and export it.

## Read only these
- `grep -n "def claim\|def supervise\|def collect\|def export_task" scripts/local-coder/task_queue.py`,
  then each of those functions
- `sed -n 1,75p tests/aiplatform/test_queue_occupancy_log.py` (how a test loads the module and calls
  `supervise`)

## Do
1. `Queue.claim(self, task: Task, worker: int | None = None) -> Task`: also store `worker` on the
   task. Existing callers that pass no worker still work and store None.
2. In `supervise`, keep `slots: dict[str, int]`, task id to worker number. Just before each claim,
   drop the ids that are no longer in `running`, take the lowest number from 1 to `workers` that is
   not in use, store it, and pass it to `claim`. Do not change which tasks run or how many at once.
3. In `export_task`, add `"worker"`: the stored number when the state is `running` and the value is
   an int (not a bool) of at least 1, else None. A task file from before this change has no
   `worker` key.
4. Create `tests/aiplatform/test_queue_worker_number.py`. Do not edit any other test.

## Edge cases (as tests)
- two tasks running at once get 1 and 2 (block the fake runners on `threading.Event`s; give every
  wait a timeout of 5 s);
- worker 1's task ends while worker 2's still runs: the next task gets 1, and the running one still
  has 2;
- worker 2's task ends first: the next task gets 2;
- with one worker, three tasks in turn all get 1;
- the export gives the number while running and None once the task is in review;
- the export gives None for a running task whose file has no `worker`, or has `True`, `0` or `"2"`.

## Done when
Every check above passes in /work. Change only the listed paths. Then submit.
