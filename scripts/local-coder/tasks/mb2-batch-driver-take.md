---
id: mb2-batch-driver-take
kind: feature
priority: 21
steps: 60
minutes: 30
data_class: public
depends_on: [mb1-batch-driver-step]
allowed_paths:
  - src/aiplatform/inference/mlx_batch.py
  - tests/aiplatform/test_mlx_batch_take.py
checks:
  - python -m pytest -q tests/aiplatform/test_mlx_batch_take.py tests/aiplatform/test_mlx_batch.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/inference/mlx_batch.py tests/aiplatform/test_mlx_batch_take.py
  - ruff format --check src/aiplatform/inference/mlx_batch.py tests/aiplatform/test_mlx_batch_take.py
---
# Batched decode driver: write `take` and `close`

## Goal
R-64. `BatchDriver.add`, `step` and `live` are written (task mb1). Write the bodies of `take`
and `close` in `src/aiplatform/inference/mlx_batch.py` as their docstrings say, then delete the
`_not_written` function and its use (no stub is left after this task). Create the new file
`tests/aiplatform/test_mlx_batch_take.py` with about 9 tests.

## Read only these
- `cat src/aiplatform/inference/mlx_batch.py` (about 180 lines).
- `sed -n 1,80p tests/aiplatform/test_mlx_batch.py`: copy its `FakeGen` class into your new test
  file (do not import it from there).

## Rules
- Do not change any class docstring, signature, constant or field (pinned by
  `tests/aiplatform/test_pivot_contracts.py`). Replace the `take` docstring's "Raises ... with
  the body." sentence by a proper `Raises:` section (`KeyError`, `BaseException`).
- `take(stream)`: `s = self.streams[stream]` (a missing id raises `KeyError` by itself).
  `while not s.buffer and not s.done: self.step()`. If the buffer is empty and `self.error` is
  not None, `raise self.error`. Else return `list(s.buffer)` and clear the buffer.
- `close(stream)`: `s = self.streams.pop(stream, None)`; return when None. When `s.done` is
  False: `self.gen.remove([s.uid])` and delete `s.uid` from `by_uid`.
- `step` may raise inside `take`; let it propagate (mb1's `step` already records the error).

## Tests to write
1. `take` on a fresh stream runs steps and returns exactly one token.
2. Two streams: `take(0)` steps once, so stream 1's buffer already holds one token; `take(1)`
   then returns it without stepping (check `len(gen.live[1])` did not change between the calls).
3. A stream whose reader is slow (not read for 3 steps driven by `take` on the other stream)
   returns all 3 buffered tokens in order on its next `take`.
4. A finished stream: `take` returns the rest ending with `finish="stop"`, then `[]` on the
   next call without stepping.
5. `take` on an id never added raises `KeyError`; so does `take` after `close`.
6. `close` on a live stream calls `gen.remove([uid])` once and `live` drops by 1; a second
   `close` does nothing more (`gen.removed == [uid]`).
7. `close` on a finished stream does not call `remove`.
8. After `gen.fail = RuntimeError("boom")`, `take` on a stream with an empty buffer raises it;
   another stream that still had a buffered token gets that token first, then the error.
9. Interleaving: streams with scripts `[1, 2, 0]` and `[5, 0]` read alternately until both are
   done give `[1, 2, 0]` and `[5, 0]` (tokens only), and `gen.live` ends empty.

Give every test a one-line docstring and `-> None`. Run `ruff format` on both files at the end.

## Do not
Change `add`, `step`, `live` or any other file.

## Done when
Every command under `checks` passes and `grep -n _not_written src/aiplatform/inference/mlx_batch.py`
prints nothing.
