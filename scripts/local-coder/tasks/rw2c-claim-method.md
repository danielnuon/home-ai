---
id: rw2c-claim-method
kind: feature
risk: R2
priority: 1
steps: 25
minutes: 25
data_class: public
allowed_paths:
  - src/aiplatform/inference/worker.py
checks:
  - python -m pytest -q tests/aiplatform/test_inference_worker_router.py tests/aiplatform/test_inference_engine_service.py tests/aiplatform/test_inference_selector.py tests/aiplatform/test_rw1_strong_window.py
  - ruff check src/aiplatform/inference/worker.py
  - ruff format --check src/aiplatform/inference/worker.py
  - mypy --follow-imports=silent src/aiplatform/inference/worker.py
---
# Model worker: look up the model and count the call in one step

## Goal
A later task lets the worker switch models. First make sure that a call can never pick a model and then lose it before the call is counted. In src/aiplatform/inference/worker.py the lookup moves from `_attempt` to a new `_claim`, which finds the model and adds 1 to `active` under one lock. Everything after the claim is inside the `try` that subtracts it again. Without a switch, calls behave as today. Run this script:
```python
from pathlib import Path

path = Path("src/aiplatform/inference/worker.py")
text = path.read_text()
old = '''        self.active = 0
        self.long_active = 0
'''
new = '''        self.active = 0
        self.switching = False  # true while a mode switch waits or runs; nothing sets it yet
        self.long_active = 0
'''
assert text.count(old) == 1, old
text = text.replace(old, new)
old = '''        model = call.model or self.arbiter.serving_model(call.family)
        if model is None or model not in self.arbiter.state.loaded:
            raise NotLoaded(f"{call.family} waits for its batch window")
        queued = time.perf_counter()
        if call.priority is Priority.INTERACTIVE:
            return self._interactive(call, model, seed, queued)
        with self.batch_slots:
            return self._stream(call, model, seed, queued)

    def _interactive(self, call: Call, model: str, seed: int, queued: float) -> CallRecord:
'''
new = '''        queued = time.perf_counter()
        if call.priority is Priority.INTERACTIVE:
            return self._interactive(call, seed, queued)
        with self.batch_slots:
            return self._stream(call, seed, queued)

    def _claim(self, call: Call) -> tuple[str, int]:
        """Find the call's model and count the call, so that no switch falls in between."""
        with self.cond:
            self.cond.wait_for(lambda: not self.switching)
            model = call.model or self.arbiter.serving_model(call.family)
            if model is None or model not in self.arbiter.state.loaded:
                raise NotLoaded(f"{call.family} waits for its batch window")
            self.active += 1
            return model, self.active

    def _interactive(self, call: Call, seed: int, queued: float) -> CallRecord:
'''
assert text.count(old) == 1, old
text = text.replace(old, new)
old = '''            return self._stream(call, model, seed, queued)
        finally:
'''
new = '''            return self._stream(call, seed, queued)
        finally:
'''
assert text.count(old) == 1, old
text = text.replace(old, new)
old = '''    def _stream(self, call: Call, model: str, seed: int, queued: float) -> CallRecord:
'''
new = '''    def _stream(self, call: Call, seed: int, queued: float) -> CallRecord:
'''
assert text.count(old) == 1, old
text = text.replace(old, new)
old = '''        prefill_ms = self.engine.prefill_ms(model, prefill_tokens)
        with self.cond:
            self.active += 1
            streams = self.active
        counts = _Counts()
        try:
            stop = self._consume(call, model, request, (budget, spec.output_cap, counts))
        finally:
            with self.cond:
                self.active -= 1
'''
new = '''        counts = _Counts()
        model, streams = self._claim(call)
        try:
            start = time.perf_counter()
            prefill_ms = self.engine.prefill_ms(model, prefill_tokens)
            stop = self._consume(call, model, request, (budget, spec.output_cap, counts))
        finally:
            with self.cond:
                self.active -= 1
                self.cond.notify_all()
'''
assert text.count(old) == 1, old
text = text.replace(old, new)
old = '''        start = time.perf_counter()
        spec = SPECS[call.family]
'''
new = '''        spec = SPECS[call.family]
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
The existing tests must still pass. The next task (rw2a) adds the new ones.

## Read only these
- `sed -n '/    def _attempt/,/^        decode_ms = /p' src/aiplatform/inference/worker.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
