---
id: rw7-pool-loaded
kind: feature
risk: R1
priority: 2
steps: 25
minutes: 20
data_class: public
allowed_paths:
  - src/control_center/backends/engine/status.py
  - tests/control_center/test_rw7_pool_loaded.py
checks:
  - python -m pytest -q tests/control_center/test_rw7_pool_loaded.py tests/control_center/test_engine_chat.py
  - ruff check src/control_center/backends/engine/status.py tests/control_center/test_rw7_pool_loaded.py
  - ruff format --check src/control_center/backends/engine/status.py tests/control_center/test_rw7_pool_loaded.py
  - mypy --follow-imports=silent src/control_center/backends/engine/status.py
---
# Brain: the System page lists the models that are loaded

## Goal
In src/control_center/backends/engine/status.py, `EngineStatus.pool_state` lists the models the plan keeps resident, whatever the mode. During a review window that is wrong. It must list what is loaded, and read the arbiter's state once so that mode and models belong together. Run this script:
```python
from pathlib import Path

path = Path("src/control_center/backends/engine/status.py")
text = path.read_text()
old = """The pool's mode and the models the lock keeps resident, for the System page."""
new = """The pool's mode and the models that are loaded now, for the System page."""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """        arbiter = self._engine.arbiter
        mode = arbiter.mode.value
        return PoolState(
"""
new = """        state = self._engine.arbiter.state
        mode = state.mode.value
        return PoolState(
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """            loaded=list(arbiter.lock.resident_set),
"""
new = """            loaded=sorted(state.loaded),
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

## How to work
- Save each script below as a file in /tmp and run it from /work with `python3`. Each stops with an error when its old text is not found exactly once. Change a listed file only this way: never write an existing file out again with `cat >`, because you have not read all of it.
- A docstring's first line is one whole sentence on that line. When ruff names D205, shorten the sentence.
- After each step run the checks. When all pass, submit.

## Tests
Create tests/control_center/test_rw7_pool_loaded.py with exactly this:
```python
# FILE tests/control_center/test_rw7_pool_loaded.py
"""Tests that the System page shows the models that are loaded."""

from aiplatform.inference.arbiter import Mode, ModeState
from aiplatform.pipeline_engine.standin import StandInOptions, build_standin
from control_center.backends.engine.status import EngineStatus
from control_center.backends.mock.world import build_world
from control_center.events import EventBus


def test_mode_l_lists_the_loaded_models() -> None:
    """In mode L the list is the loaded set, sorted."""
    engine = build_standin(StandInOptions())
    pool = EngineStatus(build_world(EventBus(), live=True), engine).pool_state()
    assert (pool.mode, pool.label) == ("L", "Mode L")
    assert pool.loaded == sorted(engine.arbiter.state.loaded)
    assert pool.loaded


def test_a_review_window_lists_its_own_models() -> None:
    """In mode S the list is what the window loaded, not what the plan keeps resident."""
    engine = build_standin(StandInOptions())
    engine.arbiter.state = ModeState(Mode.S, {"b-model", "a-model"})
    pool = EngineStatus(build_world(EventBus(), live=True), engine).pool_state()
    assert (pool.mode, pool.label) == ("S", "Mode S")
    assert pool.loaded == ["a-model", "b-model"]
```
Leave out the `# FILE` line.

## Read only these
- `sed -n '/    def pool_state/,/    def models/p' src/control_center/backends/engine/status.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
