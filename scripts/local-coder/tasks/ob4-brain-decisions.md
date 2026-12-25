---
id: ob4-brain-decisions
kind: feature
risk: R2
priority: 3
steps: 20
minutes: 20
data_class: public
depends_on: [ob3b-outbox-faults]
allowed_paths:
  - src/control_center/backends/outbox.py
  - tests/control_center/test_ob4_brain_decisions.py
checks:
  - python -m pytest -q tests/control_center/test_ob4_brain_decisions.py tests/control_center/test_ob3_brain_outbox.py tests/control_center/test_ob3b_outbox_faults.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/control_center/backends/outbox.py tests/control_center/test_ob4_brain_decisions.py
  - ruff format --check src/control_center/backends/outbox.py tests/control_center/test_ob4_brain_decisions.py
  - mypy --follow-imports=silent src/control_center/backends/outbox.py
  - pydoclint src/control_center/backends/outbox.py
---
# Brain: hand the Owner's approval or cancel to the queue

## Goal
Brain can leave a request for the queue; now it can also leave the Owner's approval of the requirements and a cancel. The work below is finished and tested: apply it exactly and change nothing else. Never write a file named in the script as a whole.

## Step 1
Save this as /tmp/edit.py and run `python3 /tmp/edit.py` once from the repository's top folder. It prints nothing.
```python
"""Apply the finished edit once."""

from pathlib import Path

EDITS = [
    (
        "src/control_center/backends/outbox.py",
        r"""import contextlib
import os
""",
        r"""import contextlib
import json
import os
""",
    ),
    (
        "src/control_center/backends/outbox.py",
        r"""from pathlib import Path
from typing import NoReturn
""",
        r"""from pathlib import Path
""",
    ),
    (
        "src/control_center/backends/outbox.py",
        r'''def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


''',
        r"""""",
    ),
    (
        "src/control_center/backends/outbox.py",
        r"""return self._drop(item, "request", text)""",
        r"""return self._drop(item, "request.md", text)""",
    ),
    (
        "src/control_center/backends/outbox.py",
        r"""        if not re.fullmatch(ID_PATTERN, item):
            raise RefusedError("invalid work item id")
        if not text.strip():
""",
        r"""        self._validate_item(item)
        if not text.strip():
""",
    ),
    (
        "src/control_center/backends/outbox.py",
        r"""    def _validate_request(self""",
        r'''    def _validate_item(self, item: str) -> None:
        """Refuse an id that can't be part of a file name."""
        if not re.fullmatch(ID_PATTERN, item):
            raise RefusedError("invalid work item id")

    def _validate_digest(self, digest: str) -> None:
        """Refuse anything but 64 lowercase hex digits."""
        if not re.fullmatch("[0-9a-f]{64}", digest):
            raise RefusedError("invalid digest")

    def _validate_request(self''',
    ),
    (
        "src/control_center/backends/outbox.py",
        r'''"""Atomically write ``<item>.<kind>.md`` in the outbox folder.''',
        r'''"""Atomically write ``<item>.<kind>`` in the outbox folder.''',
    ),
    (
        "src/control_center/backends/outbox.py",
        r"""kind: The file kind, e.g. ``"request"``.""",
        r"""kind: The rest of the file name, e.g. ``"request.md"``.""",
    ),
    (
        "src/control_center/backends/outbox.py",
        r"""The display path ``f"queue/work/{item}/{kind}.md"``.""",
        r"""The display path ``f"queue/work/{item}/{kind}"``.""",
    ),
    (
        "src/control_center/backends/outbox.py",
        r'''filename = f"{item}.{kind}.md"''',
        r'''filename = f"{item}.{kind}"''',
    ),
    (
        "src/control_center/backends/outbox.py",
        r'''return f"queue/work/{item}/{kind}.md"''',
        r'''return f"queue/work/{item}/{kind}"''',
    ),
    (
        "src/control_center/backends/outbox.py",
        r"""        _ = item, digest
        _not_written("ob4-brain-decisions")
""",
        r"""        self._validate_item(item)
        self._validate_digest(digest)
        self._drop(item, "approved.json", _compact({"version": 1, "digest": digest}))
""",
    ),
    (
        "src/control_center/backends/outbox.py",
        r"""        _ = item
        _not_written("ob4-brain-decisions")
""",
        r'''        self._validate_item(item)
        self._drop(item, "cancelled.json", _compact({"version": 1}))


def _compact(value: dict[str, object]) -> str:
    """One line of JSON, as the queue's side expects it."""
    return json.dumps(value, separators=(",", ":")) + "\n"
''',
    ),
]
for name, old, new in EDITS:
    path = Path(name)
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, name
    path.write_text(text.replace(old, new), encoding="utf-8")
```

## Step 2
Write tests/control_center/test_ob4_brain_decisions.py with this text.
```python
"""Brain hands the Owner's approval or cancel to the queue (ob4)."""

import hashlib
import importlib
import json
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from control_center.backends.errors import ConflictError, RefusedError
from control_center.backends.outbox import Outbox

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
queue_side: Any = importlib.import_module("outbox")

DIGEST = "0123456789abcdef" * 4
DECISIONS: list[tuple[str, Callable[[Outbox, str], None], dict[str, object]]] = [
    ("approved", lambda box, item: box.approve(item, DIGEST), {"version": 1, "digest": DIGEST}),
    ("cancelled", lambda box, item: box.cancel(item), {"version": 1}),
]


@pytest.mark.parametrize(("kind", "decide", "content"), DECISIONS)
def test_a_decision_is_one_small_file(
    tmp_path: Path, kind: str, decide: Callable[[Outbox, str], None], content: dict[str, object]
) -> None:
    """Compact JSON and a newline that the queue may read; a second one is refused."""
    decide(Outbox(tmp_path), "idea-1")
    (file,) = tmp_path.iterdir()
    assert file.name == f"idea-1.{kind}.json"
    assert file.read_text() == json.dumps(content, separators=(",", ":")) + "\n"
    assert file.stat().st_mode & 0o777 == 0o644
    file.write_text("kept")
    with pytest.raises(ConflictError, match="already waiting"):
        decide(Outbox(tmp_path), "idea-1")
    assert file.read_text() == "kept"
    assert len(os.listdir(tmp_path)) == 1


@pytest.mark.parametrize("item", ["", "../x", "A", "-a", "a" * 41, "a\n", "a/b", "a.b"])
@pytest.mark.parametrize(("_kind", "decide", "_content"), DECISIONS)
def test_a_bad_item(
    tmp_path: Path, _kind: str, decide: Callable[[Outbox, str], None], _content: object, item: str
) -> None:
    """Nothing is written, and the refusal doesn't repeat the value."""
    with pytest.raises(RefusedError) as refused:
        decide(Outbox(tmp_path), item)
    assert str(refused.value) == "invalid work item id"
    assert os.listdir(tmp_path) == []


@pytest.mark.parametrize(
    "digest", ["", DIGEST[1:], DIGEST + "0", DIGEST.upper(), "g" + DIGEST[1:], DIGEST + "\n"]
)
def test_a_bad_digest(tmp_path: Path, digest: str) -> None:
    """Only 64 lowercase hex digits can name what the Owner was shown."""
    with pytest.raises(RefusedError) as refused:
        Outbox(tmp_path).approve("idea-1", digest)
    assert str(refused.value) == "invalid digest"
    assert os.listdir(tmp_path) == []


def test_without_the_folder(tmp_path: Path) -> None:
    """The Owner is told to try again."""
    box = Outbox(tmp_path / "none")
    for decide in (lambda: box.approve("idea-1", DIGEST), lambda: box.cancel("idea-1")):
        with pytest.raises(ConflictError, match="couldn't reach the queue's folder"):
            decide()


def test_the_queue_takes_all_three(tmp_path: Path) -> None:
    """Both sides agree on every name and shape, and the outbox is empty again."""
    folder, work = tmp_path / "outbox", tmp_path / "work"
    folder.mkdir()
    work.mkdir()
    box = Outbox(folder)
    assert box.request("idea-1", "Build a thing") == "queue/work/idea-1/request.md"
    queue_side.collect(folder, work)
    shown = b"# What will be built\n"
    (work / "idea-1" / "requirements.md").write_bytes(shown)
    digest = hashlib.sha256(shown).hexdigest()
    box.approve("idea-1", digest)
    box.cancel("idea-1")
    queue_side.collect(folder, work)
    assert os.listdir(folder) == []
    item = work / "idea-1"
    assert (item / "request.md").read_text() == "Build a thing"
    assert json.loads((item / "approved.json").read_text()) == {"version": 1, "digest": digest}
    assert json.loads((item / "cancelled.json").read_text()) == {"version": 1}
    box.approve("idea-1", digest)
```

## Step 3
Run the checks above. If one fails, compare your file with the text here first; a copying slip is the likely cause.

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never edit a pin test. An independent reviewer reads every line, because the queue acts on these files.

## Done when
Every check above passes in /work. Then submit.
