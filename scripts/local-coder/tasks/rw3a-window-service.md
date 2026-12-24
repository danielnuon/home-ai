---
id: rw3a-window-service
kind: feature
risk: R2
priority: 1
steps: 30
minutes: 25
data_class: public
depends_on: [rw2-worker-switch]
allowed_paths:
  - src/aiplatform/inference/service.py
  - tests/aiplatform/test_rw3a_window_service.py
checks:
  - python -m pytest -q tests/aiplatform/test_rw3a_window_service.py tests/aiplatform/test_inference_engine_service.py tests/aiplatform/test_service_batch_flags.py
  - ruff check src/aiplatform/inference/service.py tests/aiplatform/test_rw3a_window_service.py
  - ruff format --check src/aiplatform/inference/service.py tests/aiplatform/test_rw3a_window_service.py
  - mypy --follow-imports=silent src/aiplatform/inference/service.py
---
# Model worker: open and close the review window, with a deadline

## Goal
Add the methods that open and close the review window. The worker closes the window by itself at its deadline, so a crashed queue can never leave the normal model unloaded. No request reaches them yet. This file is protected: an independent reviewer reads every line. Run this script:
```python
from pathlib import Path

path = Path("src/aiplatform/inference/service.py")
text = path.read_text()
old = """import argparse
import hmac
"""
new = """import argparse
import contextlib
import hmac
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """from aiplatform.inference.arbiter import Arbiter, ArbiterSettings
"""
new = """from aiplatform.inference.arbiter import Arbiter, ArbiterSettings, Mode, SwitchRefused
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """log = logging.getLogger("aiplatform.mlx-worker")
"""
new = '''MAX_WINDOW_MINUTES = 360
"""The longest review window anyone may ask for."""

RETRY_CLOSE_S = 60.0
"""Wait before the worker tries again to close a window that did not close."""

log = logging.getLogger("aiplatform.mlx-worker")
'''
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """        self.guard = threading.Lock()
"""
new = """        self.guard = threading.Lock()
        self.window_timer: threading.Timer | None = None
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    def cancel(self, call_id: str) -> bool:
"""
new = '''    def open_window(self, minutes: object) -> None:
        """Load the reviewer model for at most ``minutes``.

        Args:
            minutes: A whole number from 1 to ``MAX_WINDOW_MINUTES``.

        Raises:
            ValueError: ``minutes`` is anything else.
            SwitchRefused: The pool is not in mode L, or a call is running.
        """
        if type(minutes) is not int or not 1 <= minutes <= MAX_WINDOW_MINUTES:
            raise ValueError(f"minutes must be a whole number from 1 to {MAX_WINDOW_MINUTES}")
        if self.worker.arbiter.mode is not Mode.L:
            raise SwitchRefused("a window opens only from mode L")
        self.worker.switch(Mode.S, Family.REVIEW)
        self._arm(minutes * 60)

    def close_window(self) -> None:
        """Bring the normal model back; does nothing when no window is open.

        A window that does not close is tried again after ``RETRY_CLOSE_S``, and the error is
        raised.
        """
        if self.worker.arbiter.mode is not Mode.S:
            return
        try:
            self.worker.switch(Mode.L)
        except Exception:
            log.exception("the review window did not close")
            self._arm(RETRY_CLOSE_S)
            raise

    def _arm(self, seconds: float) -> None:
        """Close the window after ``seconds``, in place of any earlier deadline."""
        timer = threading.Timer(seconds, self._deadline)
        timer.daemon = True
        with self.guard:
            if self.window_timer is not None:
                self.window_timer.cancel()
            self.window_timer = timer
        timer.start()

    def _deadline(self) -> None:
        """Close the window from the timer's thread."""
        with contextlib.suppress(Exception):  # logged and tried again by close_window
            self.close_window()

    def cancel(self, call_id: str) -> bool:
'''
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

## How to work
- Save each script below as a file in /tmp and run it from /work with `python3`. Each stops with an error when its old text is not found exactly once. Change a listed file only this way: never write an existing file out again with `cat >`, because you have not read all of it.
- A docstring's first line is one whole sentence on that line. When ruff names D205, shorten the sentence.
- After each step run the checks. When all pass, submit.

## Tests
Create tests/aiplatform/test_rw3a_window_service.py with exactly this:
```python
# FILE tests/aiplatform/test_rw3a_window_service.py
"""Tests that the worker opens a review window and always closes it again."""

import time
from collections.abc import Iterator

import pytest

from aiplatform.inference import service as module
from aiplatform.inference.arbiter import Arbiter, Mode, SwitchRefused
from aiplatform.inference.families import Family
from aiplatform.inference.lock import Assignment
from aiplatform.inference.service import WorkerService
from aiplatform.inference.worker import Worker
from tests.aiplatform.inference_world import make_engine, make_lock


@pytest.fixture
def service() -> Iterator[WorkerService]:
    """A service in mode L whose review model, ``coder``, is loaded only in a window."""
    lock = make_lock()
    lock.assignments[Family.CODE] = Assignment("conv")
    lock.assignments[Family.REVIEW] = Assignment("conv", strong_model="coder")
    arbiter = Arbiter(lock, make_engine())
    arbiter.start()
    made = WorkerService(Worker(arbiter), "t" * 40)
    yield made
    if made.window_timer is not None:
        made.window_timer.cancel()


def _mode(service: WorkerService) -> Mode:
    """The pool's mode."""
    return service.worker.arbiter.mode


def _wait_for_l(service: WorkerService) -> bool:
    """Whether the pool is back in mode L within five seconds."""
    end = time.monotonic() + 5
    while _mode(service) is not Mode.L and time.monotonic() < end:
        time.sleep(0.01)
    return _mode(service) is Mode.L


def test_open_and_close(service: WorkerService) -> None:
    """A window opens once, and closing twice is no error."""
    service.open_window(5)
    assert _mode(service) is Mode.S
    assert "coder" in service.worker.arbiter.state.loaded
    timer = service.window_timer
    assert timer is not None
    assert (timer.interval, timer.daemon) == (300, True)
    with pytest.raises(SwitchRefused, match="only from mode L"):
        service.open_window(5)
    service.close_window()
    assert _mode(service) is Mode.L
    service.close_window()
    assert len(service.worker.arbiter.history) == 3


@pytest.mark.parametrize("minutes", [0, -1, 361, True, "5", 5.0, None])
def test_bad_minutes_open_nothing(service: WorkerService, minutes: object) -> None:
    """Only a whole number from 1 to 360 opens a window."""
    with pytest.raises(ValueError, match="minutes"):
        service.open_window(minutes)
    assert _mode(service) is Mode.L
    assert service.window_timer is None


@pytest.mark.parametrize("minutes", [1, 360])
def test_both_ends_of_the_range_are_fine(service: WorkerService, minutes: int) -> None:
    """The shortest and the longest window open."""
    service.open_window(minutes)
    assert _mode(service) is Mode.S


def test_the_deadline_closes_the_window(service: WorkerService) -> None:
    """Without any request the window closes by itself."""
    service.open_window(5)
    service._arm(0.05)
    assert _wait_for_l(service)


def test_a_failed_close_is_tried_again(
    service: WorkerService, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The error reaches the caller, and the timer closes the window a little later."""
    monkeypatch.setattr(module, "RETRY_CLOSE_S", 0.05)
    service.open_window(5)
    switch, failed = service.worker.switch, []

    def once(mode: Mode) -> None:
        if not failed:
            failed.append(mode)
            raise SwitchRefused("made-up reason")
        switch(mode)

    monkeypatch.setattr(service.worker, "switch", once)
    with pytest.raises(SwitchRefused, match="made-up reason"):
        service.close_window()
    assert _wait_for_l(service)


def test_a_new_deadline_replaces_the_old_one(service: WorkerService) -> None:
    """Only the newest timer runs."""
    service._arm(60)
    first = service.window_timer
    service._arm(60)
    assert first is not None
    assert first.finished.is_set()
    assert service.window_timer is not first
```
Leave out the `# FILE` line.

## Read only these
- `grep -n '^def \|^class \|    def ' src/aiplatform/inference/service.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
