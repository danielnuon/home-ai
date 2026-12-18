---
id: wt1-vault-stamp
kind: feature
priority: 40
steps: 80
minutes: 35
data_class: public
allowed_paths:
  - src/aiplatform/vault/watch.py
  - tests/aiplatform/test_vault_watch.py
checks:
  - python -m pytest -q tests/aiplatform/test_vault_watch.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/vault/watch.py tests/aiplatform/test_vault_watch.py
  - ruff format --check src/aiplatform/vault/watch.py tests/aiplatform/test_vault_watch.py
  - mypy src/aiplatform/vault/watch.py
---
# Vault watcher: write `stamp` and `changed`

## Goal
Write the bodies of `stamp` and `changed` in `src/aiplatform/vault/watch.py` exactly as their
docstrings say. Then delete the `_not_written` function, the `NoReturn` import and the
`_ = (...)` lines. Create `tests/aiplatform/test_vault_watch.py` with about 7 tests.

## Read only these
- `cat src/aiplatform/vault/watch.py` (about 80 lines).
- `grep -n "class DataClass" -A8 src/aiplatform/tool_server/identity.py`
- `grep -n "CLASS_DIRS\|def class_dir" -A4 src/aiplatform/vault/layout.py`

## Rules
- Do not change docstrings, signatures, constants or the module docstring. They are pinned by
  `tests/aiplatform/test_pivot_contracts.py`.
- Use `os.walk(class_dir(root, cls), followlinks=False)`, prune with `dirnames[:] = [...]`, and
  `os.lstat` each file. Catch `FileNotFoundError` per file and skip it. If the class folder is
  missing, return `(0, 0, 0)`.
- `changed` loops over `list(DataClass)`.

## Tests to write
Build vaults in `tmp_path` with `class_dir(tmp_path, DataClass.PUBLIC)` and `mkdir(parents=True)`.
1. A missing class folder gives `(0, 0, 0)`.
2. Two notes give a count of 2 and a size equal to the sum of their byte lengths.
3. A `.txt` file, a `.hidden.md` file and a note inside a `.git` folder are not counted.
4. A symlink to a note (`os.symlink`) is not counted.
5. Rewriting a note with `os.utime(path, ns=(t, t + 5_000_000_000))` changes the stamp.
6. `changed(root, {})` returns every class in enum order; calling it again with the returned
   stamps returns `[]`; then adding a note under PUBLIC returns `[DataClass.PUBLIC]`.
7. With `monkeypatch.setattr(watch, "MAX_FILES", 2)` and 3 notes, the count is 2.
Give every test a one-line docstring and `-> None`. Run `ruff format` on both files at the end.
