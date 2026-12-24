---
id: ob2-collect
kind: feature
risk: R2
priority: 4
steps: 70
minutes: 40
data_class: public
depends_on: [ob2b-store-decision]
allowed_paths:
  - scripts/local-coder/outbox.py
  - tests/aiplatform/test_ob2_collect.py
checks:
  - python -m pytest -q tests/aiplatform/test_ob2_collect.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/outbox.py tests/aiplatform/test_ob2_collect.py
  - ruff format --check scripts/local-coder/outbox.py tests/aiplatform/test_ob2_collect.py
  - mypy --follow-imports=silent scripts/local-coder/outbox.py
  - pydoclint scripts/local-coder/outbox.py
---
# Queue: turn waiting decisions into work items

## Goal
Write the body of `collect` in scripts/local-coder/outbox.py, exactly as its docstring says. `read_checked`, `_store_request(work, item, text)` and `_store_decision(folder, kind, text)` are already there; the last two return False for "already there". Use them and don't change them. Use one private helper that handles one file and returns its line, and one that removes the outbox file. "Not a folder" and "a symbolic link" for `work / item` are checked with `os.lstat`. Delete only the `_ = ...` and `_not_written(...)` lines of `collect`. It is the last stub: delete `_not_written` and the NoReturn import too.
Change outbox.py only with a short python3 script that replaces or inserts the few lines named here. Never write the whole file again: its docstrings are pinned by a test.

## Tests
Create tests/aiplatform/test_ob2_collect.py. Copy the `LOCAL_CODER` and `sys.path.insert` lines of tests/aiplatform/test_factory_contracts.py, then `import outbox`. Use tmp_path.
- A request makes work/<item>/request.md with the exact text; the outbox is empty afterwards and the line is "idea-a: took request.md".
- The same request again is "ignored" and an edited request.md keeps its bytes.
- approved.json for an unknown item is refused. For a known item it is stored; the same approval again is ignored; one with another digest replaces it. A second cancel is ignored.
- A request and its cancel waiting together are both taken, the request first; so are a request and its approval. Assert the lines and the files.
- A folder named idea-a.request.md with a file in it can't be removed: its refusal and "idea-a: could not remove request.md" are listed, and a good request that sorts after it is still taken. An empty folder is removed.
- "../x.request.md" can't be a file name, so test: "Bad.request.md", ".request.md" (skipped), "x" with no dot, "x.merge.json", and a 41-character id. None makes a folder, and no line repeats the bad name.
- A symbolic link in the outbox is refused and removed; its target is untouched. work/<item> as a symbolic link to another folder is refused and nothing is written there.
- A leftover .new-<item> folder doesn't block the request.
- `os.rename` raising OSError (monkeypatch) keeps the outbox file and gives the "failed" line; the next pass takes it.
- 51 files: 50 lines, one file left. A missing outbox gives [].

## Read only these
- `sed -n '/^OUTBOX/,/^def _not_written/p;/^def _store_request/,$p' scripts/local-coder/outbox.py`
- `sed -n 1,25p tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
