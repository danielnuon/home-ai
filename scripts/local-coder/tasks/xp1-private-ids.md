---
id: xp1-private-ids
kind: feature
risk: R2
priority: 4
steps: 80
minutes: 50
data_class: public
allowed_paths:
  - scripts/local-coder/export_privacy.py
  - tests/aiplatform/test_xp1_private_ids.py
checks:
  - python -m pytest -q tests/aiplatform/test_xp1_private_ids.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/export_privacy.py tests/aiplatform/test_xp1_private_ids.py
  - ruff format --check scripts/local-coder/export_privacy.py tests/aiplatform/test_xp1_private_ids.py
  - mypy --follow-imports=silent scripts/local-coder/export_privacy.py
  - pydoclint scripts/local-coder/export_privacy.py
---
# Export privacy: private jobs, neutral ids and redaction

## Goal
Write the bodies of `is_private`, `load_salt`, `neutral_id`, `private_words` and `redact` in scripts/local-coder/export_privacy.py, exactly as their docstrings say, then delete `_not_written` and the `NoReturn` import. Do not change any docstring, signature or constant: tests/aiplatform/test_factory_contracts.py pins them. Never edit that pin test. Standard library only (`hashlib`, `hmac`, `os`, `re`, `secrets`, `stat`); import `run_export` inside `is_private` (it is a sibling module in scripts/local-coder) and read `run_export.SHOWN_CLASSES`. This handles private data: an independent reviewer reads every line.

`load_salt` details: open with `os.open(path, os.O_RDONLY | os.O_NOFOLLOW)`, `os.fstat` the descriptor, refuse anything that is not `stat.S_ISREG` or whose size is not `SALT_BYTES` by raising `OSError` with a message that names the problem (never the bytes). Create with `os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)`, write all bytes, close, then return them. On `FileExistsError` read the existing file as above. A missing `root` folder raises `OSError` (do not create it).

Create tests/aiplatform/test_xp1_private_ids.py. Load the module the way tests/aiplatform/test_factory_contracts.py does (copy its `LOCAL_CODER` and `sys.path.insert` lines, then `import export_privacy`). Use made-up ids and titles only. Tests:
- `is_private`: `{"data_class": "public"}` and `{"data_class": "internal"}` and `{}` are not private; `"restricted"`, `"untrusted"`, `"Public"`, `None` and `"x"` are private.
- `neutral_id("fin1-tax-totals", b"k" * 32)` equals the documented hmac expression computed in the test, starts with `"private-"`, has 12 hex characters after it, is the same on a second call, and differs for another salt or another id.
- `load_salt(tmp_path)` creates `.export-salt` of 32 bytes with mode 0o600 (check `stat.S_IMODE`), and a second call returns the same bytes. A 31-byte file raises OSError; a symlink named `.export-salt` (pointing at a 32-byte file) raises OSError; a directory named `.export-salt` raises OSError; a missing root raises OSError. No error message contains the file's bytes.
- `private_words`: two tasks, one restricted with id `"hl-secret-1"` and title `"Quarterly tax worksheet"`, one public with id `"pub-1"` and title `"Fix lint"`: the result maps `"hl-secret-1"` to its neutral id and `"Quarterly tax worksheet"` to `"Private task"`, and has no key for the public task. A private title under 8 characters is not a key; a private title equal to a public task's title is not a key.
- `redact`: replaces an id inside a sentence (`"waiting on hl-secret-1."`); leaves `"hl-secret-10"` and `"xhl-secret-1"` and `"hl-secret-1_b"` alone; replaces the longest word first when one word contains another (`{"ab-1": "X", "ab-1-c": "Y"}` on `"ab-1-c ab-1"` gives `"Y X"`); is case-sensitive; with an empty mapping returns the text unchanged.
- A Hypothesis property (max_examples=200): for any text drawn from letters, digits, spaces and `-`, `redact(text + " hl-secret-1 " + text, words)` never contains `"hl-secret-1"` as a whole word (check with the same boundary regex).

## Read only these
- `sed -n 1,140p scripts/local-coder/export_privacy.py`
- `grep -n "SHOWN_CLASSES" scripts/local-coder/run_export.py`
- `sed -n 1,25p tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
