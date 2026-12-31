---
id: af6a-file-ops
kind: feature
risk: R2
priority: 14
steps: 60
minutes: 40
data_class: public
depends_on: [af5b-loop-read, sa3-later-ops]
allowed_paths:
  - src/aiplatform/pipeline_engine/endpoints.py
  - tests/aiplatform/test_af6a_file_ops.py
checks:
  - python -m pytest -q tests/aiplatform/test_af6a_file_ops.py tests/aiplatform/test_front_door.py tests/control_center/test_engine_chat.py
  - ruff check src/aiplatform/pipeline_engine/endpoints.py tests/aiplatform/test_af6a_file_ops.py
  - ruff format --check src/aiplatform/pipeline_engine/endpoints.py tests/aiplatform/test_af6a_file_ops.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/endpoints.py
  - pydoclint src/aiplatform/pipeline_engine/endpoints.py
---
# Files in chat: add, remove and open one

## Goal
In class `ChatEndpoints`. The box is `self.loop.files.box`; with `self.loop.files` None each of these is refused with "Files can't be attached here." `handle` also catches `FileRefusedError` and `FileBoxError`. Three operations for `"brain"`:
- `chat.file_add` takes `name` and `data` (base64 text). Longer than `4 * (MAX_FILE_BYTES // 3 + 1)`: `extract.TOO_BIG`, before decoding. `base64.b64decode(data, validate=True)` that fails: `extract.UNREADABLE`. Then `box.add(extract.extract(name, raw), raw)`. The answer is `{"file": <view>}`; a private `_file_view` gives `{"id", "name", "kind", "pages", "cut", "size"}`.
- `chat.file_drop` takes `file`: `box.drop`, answer `{}`.
- `chat.file` takes the thread from `_lead_thread` and `file`: `box.data(file, thread["id"])`; None is refused with "That file isn't in this conversation." The answer is `{"file": <view>, "data": <base64 text>}`.
Nothing of a file, its name included, goes to the audit log.

## Tests
Create tests/aiplatform/test_af6a_file_ops.py. Drive `handle` as tests/aiplatform/test_front_door.py does, with `engine.loop.files` set as in tests/aiplatform/test_af5a_loop_submit.py.
- Add a file, `box.attach` it to a message, and `chat.file` gives the same bytes. An unsent one and one of another chat are refused.
- Bad base64, too long, a ".docx", and files switched off: the exact words. A dropped file is gone.
- Another caller's user ID gets "forbidden" for all three. The audit events hold no name.

## Read only these
- `sed -n '/        self._ops: dict/,/        }$/p;/    def handle/,/    def thread_view/p' src/aiplatform/pipeline_engine/endpoints.py`
- `sed -n '/^UID/,/^def discord/p' tests/aiplatform/test_front_door.py`

## Boundaries
Only the listed paths. Docstrings, signatures and UPPERCASE names stay as they are unless a step names them; test_factory_contracts.py pins them. When no stub is left, delete `_not_written` and its import, say "The docstrings" in place of "Queue task ... writes the bodies; the docstrings", and drop unneeded `# noqa: DOC502`. Change a file with a short python3 script, never by writing it again. No network, no new packages, only made-up values. Never put a file's words or name in an error or a log. An independent reviewer reads every line.

## Done when
All checks pass.
