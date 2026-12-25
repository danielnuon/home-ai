---
id: cl7-shelf-timer
kind: feature
risk: R1
priority: 14
steps: 60
minutes: 40
data_class: public
depends_on: [cl6-shelf-wiring]
allowed_paths:
  - src/control_center/chat_watch.py
  - src/control_center/app.py
  - tests/control_center/test_cl7_shelf_timer.py
checks:
  - python -m pytest -q tests/control_center/test_cl7_shelf_timer.py tests/control_center/test_live_vault_lifetime.py
  - ruff check src/control_center/chat_watch.py src/control_center/app.py tests/control_center/test_cl7_shelf_timer.py
  - ruff format --check src/control_center/chat_watch.py src/control_center/app.py tests/control_center/test_cl7_shelf_timer.py
  - mypy --follow-imports=silent src/control_center/chat_watch.py src/control_center/app.py
  - pydoclint src/control_center/chat_watch.py src/control_center/app.py
---
# Chat list: chats whose time is up go by themselves

## Goal
1. Create src/control_center/chat_watch.py in the shape of src/control_center/schedule_watch.py: `async def watch_chats(sweep: Callable[[], bool], changed: Callable[[str], object], seconds: float = 600.0) -> None`. Loop forever: `await asyncio.to_thread(sweep)`, at once and then every `seconds`; when it answers True, `changed("chat")`. Any `Exception` counts as nothing gone and the loop goes on. Cancelling ends it.
2. src/control_center/app.py, `lifespan`, in the `live` branch next to `watch_schedule`: `tasks.append(asyncio.create_task(watch_chats(backends.chat.sweep, backends.bus.changed)))`.

## Tests
Create tests/control_center/test_cl7_shelf_timer.py. Use `asyncio.run` and a `seconds` of 0.01.
- The first sweep comes at once; more follow.
- `changed("chat")` is called for each sweep that answers True and for none that answers False.
- A sweep that raises doesn't end the loop: the next one is made.
- Cancelling ends it.
- The live Brain starts it with `backends.chat.sweep` and `backends.bus.changed`, in the way tests/control_center/test_live_vault_lifetime.py checks the other watchers; a Brain with mock data doesn't.

## Read only these
- `cat src/control_center/schedule_watch.py`
- `sed -n '/    async def lifespan/,/            yield/p' src/control_center/app.py`
- `sed -n '1,75p' tests/control_center/test_live_vault_lifetime.py`

## Boundaries
Only the listed paths. Docstrings, signatures and UPPERCASE names that exist stay as they are unless a step above names them. Change an existing file only with a short python3 script that replaces or inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values.

## Done when
All checks pass.
