---
id: cl4-f1
kind: feature
risk: R2
priority: 14
steps: 50
minutes: 35
data_class: public
depends_on: [cl4-shelf-ops]
allowed_paths:
  - src/aiplatform/pipeline_engine/shelf_ops.py
  - tests/aiplatform/test_cl4_shelf_ops.py
checks:
  - python -m pytest -q tests/aiplatform/test_cl4_shelf_ops.py
  - ruff check src/aiplatform/pipeline_engine/shelf_ops.py tests/aiplatform/test_cl4_shelf_ops.py
  - ruff format --check src/aiplatform/pipeline_engine/shelf_ops.py tests/aiplatform/test_cl4_shelf_ops.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/shelf_ops.py
  - pydoclint src/aiplatform/pipeline_engine/shelf_ops.py
---
# Chat list: let Brain call the operations

## Goal
`ShelfOps` in `shelf_ops.py` has its methods, but nothing can call them. Four changes:
1. Add `def ops(self) -> dict[str, Callable[[Json], Json]]` with the docstring "The operations, by name, for ``ChatEndpoints`` to serve to Brain." and the keys `chat.rename`, `chat.pin`, `chat.archive`, `chat.put_back`, `chat.delete`, `chat.purge`, `chat.sweep`. Each value is the method inside `_plain(method)`.
2. Add a module function `_plain(op)` that returns a function which calls `op(request)` and turns a `ShelfError` into `EndpointError(str(error))`, `from None`.
3. `purge` refuses a deleted temporary chat that is older than 24 hours. Delete the whole `if thread is not None and thread["temporary"]` block and the line before it. The only refusal left is `state.deleted_at is None`. Remove the datetime import.
4. Import `NO_TITLE`, `NOT_DELETED` and `ShelfError` from `chat_shelf` and delete the two copies here.

## Tests
Append these to tests/aiplatform/test_cl4_shelf_ops.py, with its helpers `make_shelf_ops`, `_make_chat` and `Clock`:
- `set(ops.ops())` is exactly the seven names.
- Through `ops.ops()["chat.delete"]`, a thread of kind "case" raises EndpointError with NOT_A_CHAT, and the halt list stays empty.
- Through `ops.ops()`, each of the six ops with a thread answers its id for a chat made for it (archive before put_back, delete before purge).
- A temporary chat made 25 hours ago is deleted, then purged: the answer is its id and `store.thread(id)` is None.
- Halt runs after the chat is marked: build `ShelfOps(shelf, halt, ...)` with a `halt` that records `shelf.state(id).deleted_at is not None`; it recorded True.
- After every op on a chat titled "Zebra plan", and a rename to "Quokka list", neither word is in `str(audit.events)`.

## Read only these
- `cat src/aiplatform/pipeline_engine/shelf_ops.py`
- `sed -n '1,90p' tests/aiplatform/test_cl4_shelf_ops.py`

## Boundaries
Only the two listed paths. Change existing files with short python3 scripts that replace or append the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values.

## Done when
All checks pass.
