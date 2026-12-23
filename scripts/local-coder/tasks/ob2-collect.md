---
id: ob2-collect
kind: feature
risk: R2
priority: 4
steps: 80
minutes: 60
data_class: public
depends_on: [ob1-read-checked]
allowed_paths:
  - scripts/local-coder/outbox.py
  - tests/aiplatform/test_ob2_collect.py
checks:
  - python -m pytest -q tests/aiplatform/test_ob2_collect.py tests/aiplatform/test_ob1_read_checked.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/outbox.py tests/aiplatform/test_ob2_collect.py
  - ruff format --check scripts/local-coder/outbox.py tests/aiplatform/test_ob2_collect.py
  - mypy --follow-imports=silent scripts/local-coder/outbox.py
  - pydoclint scripts/local-coder/outbox.py
---
# Queue: turn waiting decisions into work items

## Goal
Write the body of `collect` in scripts/local-coder/outbox.py, exactly as its docstring says. Delete only that function's `_ = ...` and `_not_written(...)` lines and, where present, its `# noqa: DOC502 ...` comment. It is the last stub: delete `_not_written` and the NoReturn import too. Use one private helper for a request and one for the other kinds. Remove a leftover `.new-<item>` with `shutil.rmtree` only after checking with `os.lstat` that it is a real folder; otherwise `os.unlink` it. Create files with mode 0o600 and folders with 0o700, and fsync each file.

## Tests
Create tests/aiplatform/test_ob2_collect.py. Load the module by path as `_load` does. Use tmp_path.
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
- `sed -n '/^OUTBOX/,/^def _not_written/p;/^def collect/,$p' scripts/local-coder/outbox.py`
- `sed -n '/^def _load/,/^def _contract/p' tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
