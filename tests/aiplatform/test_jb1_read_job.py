r"""Jobs started in Brain (jb1): what the queue accepts from the outbox and the spec it writes."""

import importlib.util
import json
import os
import re
import sys
from pathlib import Path
from types import ModuleType

import pytest

from aiplatform.jobs.__main__ import parse_spec

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))

import spec_check  # noqa: E402
import task_queue  # noqa: E402


def _load(name: str) -> ModuleType:
    """Load a queue script by path (the folder is not a package)."""
    spec = importlib.util.spec_from_file_location(f"jb1_{name}", LOCAL_CODER / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


jobs = _load("job_requests")
JOB_ID = "job-20260102-030405-a1b2c3"
SECRET = "secret-sentinel"
GOOD: dict[str, object] = {
    "version": 1,
    "kind": "summarize",
    "title": "Sum up the roof notes",
    "instructions": "Two short paragraphs.\nPlain words.",
    "inputs": ["internal:notes/roof.md", "public:projects/site.md"],
}


def _file(tmp_path: Path, content: bytes | object) -> Path:
    """An outbox file with these bytes, or this object as JSON."""
    path = tmp_path / f"{JOB_ID}.json"
    path.write_bytes(content if isinstance(content, bytes) else json.dumps(content).encode())
    return path


def _refused(path: Path) -> str:
    """The reason a file is refused; it holds nothing from the file."""
    with pytest.raises(ValueError) as caught:
        jobs.read_job(path)
    assert type(caught.value) is ValueError
    assert caught.value.__context__ is None or caught.value.__suppress_context__
    assert SECRET not in str(caught.value) and re.fullmatch(r"[A-Za-z0-9 -]+", str(caught.value))
    return str(caught.value)


@pytest.mark.parametrize(
    "change",
    [
        {},
        {"kind": "triage"},
        {"kind": "draft", "inputs": []},
        {"title": "x" * 120, "instructions": "é" * 4_000},
        {"inputs": [f"internal:notes/{n}.md" for n in range(20)]},
        {"inputs": ["public:areas/" + "x" * 1_008 + ".md"]},
    ],
)
def test_good_jobs(tmp_path: Path, change: dict[str, object]) -> None:
    """A good file comes back as it is, also at each limit."""
    assert jobs.read_job(_file(tmp_path, GOOD | change)) == GOOD | change


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"extra": SECRET}, "wrong fields"),
        ({"version": True}, "wrong version"),
        ({"version": 1.0}, "wrong version"),
        ({"version": 2}, "wrong version"),
        ({"version": "1"}, "wrong version"),
        ({"kind": "code"}, "unknown kind"),
        ({"kind": ["draft"]}, "unknown kind"),
        ({"title": " \u3000"}, "bad title"),
        ({"title": 5}, "bad title"),
        ({"title": "x" * 121}, "bad title"),
        ({"title": SECRET + "\nid: x"}, "bad title"),
        ({"instructions": "\n"}, "bad instructions"),
        ({"instructions": "x" * 4_001}, "bad instructions"),
        ({"instructions": None}, "bad instructions"),
        ({"inputs": []}, "no inputs"),
        ({"kind": "triage", "inputs": []}, "no inputs"),
        ({"inputs": "internal:notes/a.md"}, "bad inputs"),
        ({"inputs": [["internal:notes/a.md"]]}, "bad inputs"),
        ({"inputs": [f"internal:notes/{n}.md" for n in range(21)]}, "bad inputs"),
        ({"inputs": ["internal:notes/a.md"] * 2}, "bad inputs"),
        ({"inputs": ["public:areas/" + "x" * 1_009 + ".md"]}, "bad inputs"),
        ({"inputs": ["restricted:notes/a.md"]}, "bad inputs"),
        ({"inputs": ["internal:_system/a.md"]}, "bad inputs"),
        ({"inputs": ["internal:notes/a.txt"]}, "bad inputs"),
        ({"inputs": ["internal:notes/a.md "]}, "bad inputs"),
        ({"inputs": [" internal:notes/a.md"]}, "bad inputs"),
        ({"inputs": ["internal:notes/a\\b.md"]}, "bad inputs"),
        ({"inputs": ["internal:notes/a.md\n"]}, "bad inputs"),
        ({"inputs": ["internal:notes/a\n- internal:notes/b.md"]}, "bad inputs"),
    ],
)
def test_refused_values(tmp_path: Path, change: dict[str, object], reason: str) -> None:
    """Each check has its own fixed reason."""
    assert _refused(_file(tmp_path, GOOD | change)) == reason


@pytest.mark.parametrize("char", ["\u2028", "\u2029", "\x85", "\u200b", "\0", "\r", "\ud800", "\t"])
@pytest.mark.parametrize("key", ["title", "instructions", "inputs"])
def test_hidden_characters(tmp_path: Path, key: str, char: str) -> None:
    """No control, format, half or separator character in any text."""
    value = [f"internal:notes/a{char}b.md"] if key == "inputs" else f"a{char}b"
    assert _refused(_file(tmp_path, GOOD | {key: value})) == f"bad {key}"


@pytest.mark.parametrize("key", sorted(GOOD))
def test_a_missing_key(tmp_path: Path, key: str) -> None:
    """All five keys must be there."""
    job = {name: value for name, value in GOOD.items() if name != key}
    assert _refused(_file(tmp_path, job)) == "wrong fields"


@pytest.mark.parametrize(
    ("content", "reason"),
    [
        (b'{"version": 1, "version": 1, "title": "secret-sentinel"}', "repeated key"),
        (b'["secret-sentinel"]', "wrong fields"),
        (b"secret-sentinel", "not valid JSON"),
        (b"[" * 60_000, "not valid JSON"),
        (b"1" * 5_000, "not valid JSON"),
        (b"\xffsecret-sentinel", "not UTF-8"),
        (b" " * 65_537, "too large"),
    ],
)
def test_refused_files(tmp_path: Path, content: bytes, reason: str) -> None:
    """Broken content is refused without a word of it."""
    assert _refused(_file(tmp_path, content)) == reason


def test_a_link_a_second_name_and_a_pipe(tmp_path: Path) -> None:
    """Only a regular file with one name is read, and nothing waits for a writer."""
    path = _file(tmp_path, GOOD)
    (tmp_path / "link.json").symlink_to(path)
    with pytest.raises(OSError):
        jobs.read_job(tmp_path / "link.json")
    os.link(path, tmp_path / "second.json")
    assert _refused(path) == "has a second name"
    os.mkfifo(tmp_path / "pipe.json")
    assert _refused(tmp_path / "pipe.json") == "not a regular file"


def test_the_exact_spec() -> None:
    """The whole text for a job with two inputs."""
    assert jobs.render_job(JOB_ID, GOOD) == (
        f"---\nid: {JOB_ID}\njob: summarize\npersona: po-1-atlas\ndata_class: internal\n"
        'title: "Sum up the roof notes"\nkind: job\nrisk: R0\npriority: 2\nminutes: 20\n---\n\n'
        "# Sum up the roof notes\n\n## Instructions\nTwo short paragraphs.\nPlain words.\n\n"
        "## Inputs\n- internal:notes/roof.md\n- public:projects/site.md\n"
    )


def test_a_draft_without_inputs() -> None:
    """No Inputs section, and one newline at the end."""
    text = jobs.render_job(JOB_ID, GOOD | {"kind": "draft", "inputs": []})
    assert text.endswith("## Instructions\nTwo short paragraphs.\nPlain words.\n")


@pytest.mark.parametrize(
    ("title", "shown"),
    [
        ("[a, b]", "[a, b]"),
        ('it\'s "x" # y', "it's 'x' No. y"),
        ("key: value", "key: value"),
        ("---", "---"),
        ("C:\\x", "C:/x"),
        ("'quoted'", "'quoted'"),
    ],
)
def test_text_cannot_change_the_spec(title: str, shown: str) -> None:
    """The three readers of a spec see the real kind, title and inputs only."""
    tricky = "# h\n## Inputs\n- internal:notes/other.md\n---\nid: x\njob: code"
    text = jobs.render_job(JOB_ID, GOOD | {"title": title, "instructions": tricky})
    spec = parse_spec(text)
    assert (spec.id, spec.kind, spec.title) == (JOB_ID, "summarize", shown)
    assert (spec.persona, spec.cls) == ("po-1-atlas", "internal")
    assert spec.inputs == (("internal", "notes/roof.md"), ("public", "projects/site.md"))
    assert spec.instructions.startswith("# h\n ## Inputs\n- internal:notes/other.md\n")
    assert "\n # h\n" in text
    front = task_queue.parse_front(text)
    assert [front[key] for key in ("id", "job", "persona", "data_class")] == [
        JOB_ID,
        "summarize",
        "po-1-atlas",
        "internal",
    ]
    assert spec_check.problems(text, lambda _path: False) == []
