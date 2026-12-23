---
id: ve8-watcher-survives
kind: fix
risk: R1
priority: 25
steps: 50
minutes: 30
data_class: public
depends_on: []
gates: [done:ve3-live-watcher]
allowed_paths:
  - src/control_center/backends/vault_client.py
  - tests/control_center/test_vault_client.py
  - tests/control_center/test_vault_watch_events.py
checks:
  - python -m pytest -q tests/control_center/test_vault_client.py tests/control_center/test_vault_watch_events.py tests/control_center/test_live_vault_lifetime.py
  - mypy src/control_center/backends/vault_client.py
  - pydoclint src/control_center/backends/vault_client.py
  - ruff check src/control_center/backends/vault_client.py tests/control_center/test_vault_client.py tests/control_center/test_vault_watch_events.py
  - ruff format --check src/control_center/backends/vault_client.py tests/control_center/test_vault_client.py tests/control_center/test_vault_watch_events.py
---
# Keep the vault watcher alive when the service refuses

## Finding from review
`watch_vault` polls `AivaultVault.fingerprint()` every 3 seconds. `fingerprint` turns only
`ConflictError` into `"unavailable"`. If the service answers `forbidden`, `refused` or another mapped
error once, the error ends the watcher task without a word, and Areas, notes and Today stop
updating until Brain restarts.

One test also checks nothing: `test_vault_watch_sleep_times_are_valid` patches `asyncio.sleep` with a
mock but reads delays from a helper it never installs, so its loop runs over an empty list.

## Read only these
- `grep -n -A8 "def fingerprint" src/control_center/backends/vault_client.py`
- `sed -n 1,45p src/control_center/backends/vault_client.py`
- `sed -n 1,45p tests/control_center/test_vault_client.py` and
  `grep -n -A16 "def test_capture_and_fingerprint" tests/control_center/test_vault_client.py`
- `grep -n -A28 "def test_vault_watch_sleep_times" tests/control_center/test_vault_watch_events.py`

## Do
1. vault_client.py, `fingerprint` only: catch `BackendError` (the base class in
   `control_center.backends.errors`; import it) instead of `ConflictError`, and say in the docstring
   that any refusal reads as `"unavailable"`.
2. test_vault_client.py, new test: a client whose `_ask` raises, in turn, `ConflictError`,
   `RefusedError`, `StepUpRequiredError` and `NotFoundError` (monkeypatch, parametrized) returns
   `"unavailable"` each time.
3. test_vault_watch_events.py, `test_vault_watch_sleep_times_are_valid`: remove the unused helper and
   list. Keep the `AsyncMock` in a variable, and after the run read its `call_args_list`. Check there
   were exactly 5 sleeps and each delay is more than 0 and at most 3.

## Boundaries
Do not change `watch_vault`, `_ask` or any other test.

## Done when
Every check above passes in /work. Then submit.
