---
id: rw2a-worker-claim
kind: tests
risk: R1
priority: 1
steps: 30
minutes: 25
data_class: public
depends_on: [rw2c-claim-method]
allowed_paths:
  - tests/aiplatform/test_rw2a_worker_claim.py
checks:
  - python -m pytest -q tests/aiplatform/test_rw2a_worker_claim.py
  - ruff check tests/aiplatform/test_rw2a_worker_claim.py
  - ruff format --check tests/aiplatform/test_rw2a_worker_claim.py
---
# Model worker: tests for claiming a model

## Goal
`Worker._claim` in src/aiplatform/inference/worker.py finds a call's model and counts the call under one lock. Show that it does. Change no source file.

## How to work
- Save each script below as a file in /tmp and run it from /work with `python3`. Each stops with an error when its old text is not found exactly once. Change a listed file only this way: never write an existing file out again with `cat >`, because you have not read all of it.
- A docstring's first line is one whole sentence on that line. When ruff names D205, shorten the sentence.
- After each step run the checks. When all pass, submit.

## Tests
Create tests/aiplatform/test_rw2a_worker_claim.py with exactly this:
```python
# FILE tests/aiplatform/test_rw2a_worker_claim.py
"""Tests that a worker call claims its model and is counted in one step."""

import threading

import pytest

from aiplatform.inference.arbiter import Arbiter
from aiplatform.inference.families import Family
from aiplatform.inference.lock import Assignment
from aiplatform.inference.worker import Call, NotLoaded, Worker
from tests.aiplatform.inference_world import make_engine, make_lock

CALL = Call(Family.CONVERSE, "r", 100)


def _worker() -> Worker:
    """A worker in mode L, with a review model that is not loaded."""
    lock = make_lock()
    lock.assignments[Family.CODE] = Assignment("conv")
    lock.assignments[Family.REVIEW] = Assignment("conv", strong_model="coder")
    arbiter = Arbiter(lock, make_engine())
    arbiter.start()
    return Worker(arbiter)


def test_a_claim_returns_the_model_and_the_count() -> None:
    """Each claim adds one to the running calls."""
    worker = _worker()
    assert worker._claim(CALL) == ("conv", 1)
    assert worker._claim(CALL) == ("conv", 2)
    assert worker.active == 2


def test_a_model_that_is_not_loaded_is_not_counted() -> None:
    """A refused claim leaves the count alone."""
    worker = _worker()
    with pytest.raises(NotLoaded):
        worker._claim(Call(Family.REVIEW, "r", 100, model="coder"))
    assert worker.active == 0


def test_a_claim_waits_for_a_switch() -> None:
    """While the worker switches models a claim waits, and then goes on."""
    worker = _worker()
    worker.switching = True
    claimed: list[tuple[str, int]] = []
    thread = threading.Thread(target=lambda: claimed.append(worker._claim(CALL)))
    thread.start()
    thread.join(0.2)
    assert thread.is_alive()
    assert claimed == []
    assert worker.active == 0
    with worker.cond:
        worker.switching = False
        worker.cond.notify_all()
    thread.join(5)
    assert claimed == [("conv", 1)]


def test_a_finished_call_is_no_longer_counted() -> None:
    """After a normal call nothing is running."""
    worker = _worker()
    (record,) = worker.run(CALL)
    assert (record.model, record.streams) == ("conv", 1)
    assert worker.active == 0


@pytest.mark.parametrize("method", ["generate", "prefill_ms"])
def test_a_failed_call_is_no_longer_counted(monkeypatch: pytest.MonkeyPatch, method: str) -> None:
    """After an engine error nothing is running."""
    worker = _worker()

    def broken(*_args: object) -> object:
        raise RuntimeError("made-up engine error")

    monkeypatch.setattr(worker.engine, method, broken)
    with pytest.raises(RuntimeError, match="made-up engine error"):
        worker.run(CALL)
    assert worker.active == 0


def test_the_end_of_a_call_wakes_a_waiting_switch(monkeypatch: pytest.MonkeyPatch) -> None:
    """A thread that waits for the running calls to end is woken by the last one."""
    worker = _worker()
    running, release = threading.Event(), threading.Event()
    generate = worker.engine.generate

    def slow(*args: object) -> object:
        running.set()
        release.wait(5)
        return generate(*args)  # type: ignore[arg-type]

    monkeypatch.setattr(worker.engine, "generate", slow)
    call = threading.Thread(target=worker.run, args=(CALL,))
    call.start()
    assert running.wait(5)
    woken: list[bool] = []
    waiting = threading.Event()

    def idle() -> bool:
        waiting.set()
        return not worker.active

    def wait() -> None:
        with worker.cond:
            woken.append(worker.cond.wait_for(idle, 20))

    waiter = threading.Thread(target=wait)
    waiter.start()
    assert waiting.wait(5)
    release.set()
    call.join(5)
    waiter.join(5)
    assert woken == [True]
```
Leave out the `# FILE` line.

## Read only these
- `sed -n '/    def _claim/,/    def _interactive/p' src/aiplatform/inference/worker.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
