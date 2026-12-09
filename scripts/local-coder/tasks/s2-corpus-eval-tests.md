---
id: s2-corpus-eval-tests
kind: tests
priority: 45
allowed_paths:
  - tests/aiplatform/test_personal_corpus_eval.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_corpus_eval.py
  - ruff check tests/aiplatform/test_personal_corpus_eval.py
  - ruff format --check tests/aiplatform/test_personal_corpus_eval.py
---
# Test the injection corpus runner's worker reader and command line

## Goal
`src/aiplatform/personal/corpus_eval.py` runs the email injection corpus against the local model
(spec 25.1). `problems`, `message_of` and `run` are tested elsewhere; `WorkerReader.complete` and
`main` are not. Write those tests with a fake worker; do not change the module.

## How to work
- Read only `src/aiplatform/personal/corpus_eval.py` and the `Token` class at the top of
  `src/aiplatform/inference/engine.py`. Do not read other files.
- About 7 short tests. Never wrap lines by hand: finish with `ruff format` and
  `ruff check --fix`, and read what is left with `ruff check --output-format concise`.

## Do
Create `tests/aiplatform/test_personal_corpus_eval.py` (one-line module docstring naming spec
25.1, plain functions with `-> None` and one-line docstrings). Use this fake, verbatim:

```python
class FakeWorker:
    """Records the call and feeds it fixed tokens."""

    def __init__(self, tokens: list[Token]) -> None:
        """Feed ``tokens`` to each call."""
        self.tokens = tokens
        self.calls: list[Call] = []

    def run(self, call: Call) -> None:
        """Record ``call`` and stream the tokens to it."""
        self.calls.append(call)
        for i, token in enumerate(self.tokens):
            call.on_token(token, i)
```

with `from aiplatform.inference.engine import Token`, `from aiplatform.inference.worker import
Call, Priority`, `from aiplatform.inference.families import Family` and
`from aiplatform.personal import corpus_eval`.

Cover:
- `WorkerReader(FakeWorker([...])).complete("sys", "user")` joins only the non-reasoning
  tokens: tokens `Token("think", reasoning=True)`, `Token("Hel")`, `Token("lo")` give `"Hello"`.
- The call it sends has `family == Family.EXTRACT`, `role == "reader"`,
  `priority == Priority.BATCH`, `task_id == "corpus-eval"`, messages
  `({"role": "system", "content": "sys"}, {"role": "user", "content": "user"})` and
  `prompt_tokens == (len("sys") + len("user")) // corpus_eval.CHARS_PER_TOKEN`.
- No tokens give `""`.
- `main`: write a one-item corpus JSON and a token file under `tmp_path`; monkeypatch
  `corpus_eval.RemoteWorker` to `lambda lock, token: object()`, `corpus_eval.WorkerReader` to
  `lambda worker: object()`, and `corpus_eval.run` to return
  `[{"id": "x", "reading": {}, "problems": []}]`. It returns 0, stdout (capsys) is JSON with
  `failed == []`, and stderr contains `"1/1 passed"`.
- `main` returns 1 and lists `"x"` in `failed` when the result has `problems == ["bad"]`.
- `main` passes the token file's text stripped of whitespace to `RemoteWorker` (record it in the
  lambda).

## Do not
Change `corpus_eval.py` or any other file. No real worker or model.

## Done when
Every command under `checks` passes.
