---
id: ob2a-store-request
kind: feature
risk: R2
priority: 4
steps: 40
minutes: 35
data_class: public
depends_on: [ob1c-json-edges]
allowed_paths:
  - scripts/local-coder/outbox.py
  - tests/aiplatform/test_ob2a_store_request.py
checks:
  - python -m pytest -q tests/aiplatform/test_ob2a_store_request.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/outbox.py tests/aiplatform/test_ob2a_store_request.py
  - ruff format --check scripts/local-coder/outbox.py tests/aiplatform/test_ob2a_store_request.py
  - mypy --follow-imports=silent scripts/local-coder/outbox.py
  - pydoclint scripts/local-coder/outbox.py
---
# Queue: store a request in a new work item

## Goal
Add two private functions to scripts/local-coder/outbox.py, above `collect`, each with a docstring. Change nothing else. Neither catches an OSError.
1. `_write_new(path: Path, text: str) -> None`: `os.open` with `os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW` and mode 0o600, write the UTF-8 bytes in a loop until all are written, `os.fsync`, and close in `finally`.
2. `_store_request(work: Path, item: str, text: str) -> bool`: False when `os.path.lexists(work / item)`. Otherwise remove a leftover `work / f".new-{item}"` (`shutil.rmtree` when `os.lstat` says it is a real folder, else `os.unlink`), make that folder with mode 0o700, write `request.md` in it with `_write_new`, `os.rename` the folder to `work / item`, and return True.
Change outbox.py only with a short python3 script that replaces or inserts the few lines named here. Never write the whole file again: its docstrings are pinned by a test.

## Tests
Create tests/aiplatform/test_ob2a_store_request.py: plain test functions, at most 120 lines. Copy the `LOCAL_CODER` and `sys.path.insert` lines of tests/aiplatform/test_factory_contracts.py, then `import outbox`.
- work/idea-a/request.md holds the exact text, the file's mode is 0o600 and the folder's 0o700, and no `.new-` name is left. A second call returns False and the file keeps its bytes.
- A leftover `.new-idea-a` folder with a file in it doesn't block it. A leftover symbolic link of that name to a folder with a file: the link is gone and that file is still there.
- `work/idea-a` as a dangling symbolic link: False, and nothing is made behind it.
- `os.rename` patched to raise OSError: the error comes out and `work/idea-a` doesn't exist.
- `os.write` patched to write at most 3 bytes per call: the whole text is stored.

## Read only these
- `sed -n '/^import /p;/^from /p;/^def read_checked/p' scripts/local-coder/outbox.py`
- `sed -n 1,25p tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
