---
id: vl16-export-at-start
kind: feature
risk: R1
priority: 41
steps: 60
minutes: 40
data_class: public
depends_on: [vl15-readable-export]
replaces: [vl9-startup-export]
gates: [done:ve3-live-watcher]
allowed_paths:
  - src/control_center/app.py
  - tests/control_center/test_brain_build_export.py
checks:
  - python -m pytest -q tests/control_center/test_brain_build_export.py tests/control_center/test_live_vault_lifetime.py tests/control_center/test_vault_watch_events.py tests/control_center/test_live_data.py
  - mypy src/control_center/app.py
  - pydoclint src/control_center/app.py
  - ruff check src/control_center/app.py tests/control_center/test_brain_build_export.py
  - ruff format --check src/control_center/app.py tests/control_center/test_brain_build_export.py
---
# Write Brain's page states at start, and never let that stop Brain

## Finding from review
The first version (vl9) called `publish_build` straight from Brain's startup. A missing folder or a bad
commit file then stopped Brain from starting, for a report that is optional. It also pushed
`create_app` over the complexity limit once the vault watcher was merged.

## Read only these
- `grep -n "^def \|^async def \|^import\|^from\|lifespan" src/control_center/app.py`
- `grep -n -A24 "async def lifespan" src/control_center/app.py`
- `sed -n 15,30p src/control_center/build_export.py`
- `grep -n "build_export\|build_commit_file" src/control_center/config.py`

## Do
In app.py, import `logging`, `publish_build`, and set `log = logging.getLogger(__name__)` after the
imports. Add this function above `create_app`, and call `export_page_states(config, states)` as the
first line of `lifespan`, before any task starts. Add no `if` to `create_app` or `lifespan`.

```python
def export_page_states(config: Config, states: PageStates) -> None:
    """Write the page states for the release check; a failure is logged and Brain still starts."""
    if config.data != "live" or config.build_export is None:
        return
    try:
        publish_build(config.build_export, config.build_commit_file, build_status(True, states))
    except (OSError, ValueError) as exc:
        # An old file could vouch for pages this start didn't check, so it goes too.
        log.warning("page state export failed: %s", type(exc).__name__)
        with suppress(OSError):
            config.build_export.unlink(missing_ok=True)
```

Create tests/control_center/test_brain_build_export.py. Build the config with `load_config` on a dict:
`BRAIN_OWNER_LOGIN` `owner@example.com`, `BRAIN_DATA` `live` or `mock`, and `BRAIN_BUILD_EXPORT`,
`BRAIN_BUILD_COMMIT_FILE`, `BRAIN_VAULT_SOCKET`, `BRAIN_QUEUE_EXPORT`, `BRAIN_ENGINE_DIR` all under
`tmp_path`. Start Brain with `with TestClient(create_app(config)) as client:`. Tests:
- live, commit file `"a" * 40`: the JSON has exactly the keys `format`, `commit`, `live`, `areas`, with
  `format` 1, that commit, `live` True, and `areas` equal to the `path` and `status` of
  `build_status(True, client.app.state.page_states).areas` in order. The owner login is not in it.
- live, no commit file, and an old export already there: Brain starts, `client.get("/health")` answers
  200, the old export is gone, and one warning was logged (`caplog`) that has no path in it.
- live, commit file `"not-a-commit"`: the same three results.
- live, the export's folder does not exist: Brain starts and `/health` answers 200.
- live without `BRAIN_BUILD_EXPORT`: nothing is written in `tmp_path` by the export.
- mock with an old export file there: its bytes are unchanged.

## Boundaries
Only the two listed files. No real sockets, services or paths outside `tmp_path`.

## Done when
Every check above passes in /work. Then submit.
