---
id: ob2a-store-decision
kind: feature
risk: R2
priority: 4
steps: 60
minutes: 40
data_class: public
depends_on: [ob1-read-checked]
allowed_paths:
  - scripts/local-coder/outbox.py
  - tests/aiplatform/test_ob2a_store_decision.py
checks:
  - python -m pytest -q tests/aiplatform/test_ob2a_store_decision.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/outbox.py tests/aiplatform/test_ob2a_store_decision.py
  - ruff format --check scripts/local-coder/outbox.py tests/aiplatform/test_ob2a_store_decision.py
  - mypy --follow-imports=silent scripts/local-coder/outbox.py
  - pydoclint scripts/local-coder/outbox.py
---
# Queue: store a request or a decision in its work item

## Goal
Add three private functions to scripts/local-coder/outbox.py, above `collect`, each with a docstring. Change nothing else. None of them catches an OSError.
1. `_write_new(path: Path, text: str) -> None`: `os.open` with `os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW` and mode 0o600, write the UTF-8 bytes in a loop until all are written, `os.fsync`, and close in `finally`.
2. `_store_request(work: Path, item: str, text: str) -> bool`: False when `os.path.lexists(work / item)`. Otherwise remove a leftover `work / f".new-{item}"` (`shutil.rmtree` when `os.lstat` says it is a real folder, else `os.unlink`), make that folder with mode 0o700, write `request.md` in it with `_write_new`, `os.rename` the folder to `work / item`, and return True.
3. `_store_decision(folder: Path, kind: str, text: str) -> bool`: the target is `folder / kind`. When it exists (`os.path.lexists`), return False if `kind` is "cancelled.json", or if `_read_text(target)` equals `text`; a ValueError or OSError from that read counts as different. Otherwise unlink a leftover `folder / f".new-{kind}"`, write that file with `_write_new`, `os.replace` it to the target, and return True.

## Tests
Create tests/aiplatform/test_ob2a_store_decision.py. Copy the `LOCAL_CODER` and `sys.path.insert` lines of tests/aiplatform/test_factory_contracts.py, then `import outbox`. Use tmp_path.
- `_store_request`: work/idea-a/request.md holds the exact text, the file's mode is 0o600 and the folder's 0o700, and no `.new-` name is left. A second call returns False and the file keeps its bytes.
- A leftover `.new-idea-a` folder with a file in it doesn't block it. A leftover symbolic link of that name to a folder with a file: the link is gone and that file is still there.
- `work/idea-a` as a dangling symbolic link: False, and nothing is made behind it.
- `os.rename` patched to raise OSError: the error comes out and `work/idea-a` doesn't exist.
- `_store_decision`: a new approval is stored; the same text again gives False; another text replaces it and gives True. A second cancel gives False and keeps the first file's bytes, also with other text.
- An approved.json that is a symbolic link to a file: replaced by a real file, and the link's target keeps its bytes.
- `os.write` patched to write at most 3 bytes per call: the whole text is stored.

## Read only these
- `sed -n '/^import /p;/^from /p;/^def _read_text/,/^def _no_repeats/p' scripts/local-coder/outbox.py`
- `sed -n 1,25p tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
