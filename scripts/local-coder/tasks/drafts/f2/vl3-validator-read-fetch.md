---
id: vl3-validator-read-fetch
kind: feature
priority: 35
steps: 50
minutes: 30
data_class: public
depends_on: [vl2-validator-stub]
allowed_paths:
  - scripts/local-coder/validator.py
  - tests/aiplatform/test_factory_validator_read_fetch.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_validator_read_fetch.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/validator.py tests/aiplatform/test_factory_validator_read_fetch.py
  - ruff format --check scripts/local-coder/validator.py tests/aiplatform/test_factory_validator_read_fetch.py
---
# Validator: read_installed_commit and fetch_page_states

## Goal
Write the bodies of `read_installed_commit` and `fetch_page_states` in
`scripts/local-coder/validator.py` exactly as their docstrings say.
`read_installed_commit` reads the installed commit from ``/opt/aiplatform/current/COMMIT``.
`fetch_page_states` calls ``GET http://127.0.0.1:8406/api/build`` and returns the JSON list.

## Read only these
- `sed -n '/^def read_installed_commit(/,/^def fetch_page_states(/p' scripts/local-coder/validator.py`
- `sed -n '/^def fetch_page_states(/,/^def load_merged_items(/p' scripts/local-coder/validator.py`

## Rules
- `read_installed_commit`: open ``COMMIT_PATH``, read the line, strip whitespace, return it.
  Raise ``FileNotFoundError`` when the path does not exist.
- `fetch_page_states`: use ``requests.Session.get(BRAIN_API)``, return ``.json()``.
- Standard library plus ``requests`` (already in pyproject.toml).
- No network in tests. Mock the HTTP call.
- Remove the ``_not_written`` call and the ``_ = (...)`` line.

## Tests to write
Use ``importlib.util`` to load the module under test.
1. ``read_installed_commit`` with a mock file containing ``"abc123\n"`` returns ``"abc123"``.
2. ``read_installed_commit`` with a mock file containing ``"def456"`` (no newline) returns ``"def456"``.
3. ``read_installed_commit`` with a non-existent path raises ``FileNotFoundError``.
4. ``fetch_page_states`` with a mocked session returning ``[{"id": "1", "state": "ok", "pages": []}]`` returns that list.
5. ``fetch_page_states`` with a mocked session returning ``[]`` returns ``[]``.
6. ``fetch_page_states`` with a mocked session returning ``[{"id": "2", "state": "not_built", "pages": [{"path": "src/a.py", "state": "ok"}]}]`` returns that list.
7. ``read_installed_commit`` with a mock file containing ``"  ghi789  \n"`` returns ``"ghi789"``.
8. ``fetch_page_states`` with a mocked session raising ``requests.ConnectionError`` propagates it.
9. ``fetch_page_states`` with a mocked session returning non-JSON raises ``requests.JSONDecodeError``.
10. Property test: ``read_installed_commit`` always returns a non-empty string when the file exists.

## Done when
Every command under `checks` passes.
