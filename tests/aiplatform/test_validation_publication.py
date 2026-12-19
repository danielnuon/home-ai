"""Post-install evidence must be fresh, complete and safe to consume after a failed update."""

import json
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.aiplatform.test_factory_validator_main import _load_module, _run_main, vl


def test_one_clock_read_for_the_entire_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """All reports from a pass refer to the same instant in UTC."""
    calls = []
    fixed = datetime(2026, 3, 1, 1, 2, 3, 456, tzinfo=UTC)

    def now(zone):
        calls.append(zone)
        return fixed

    monkeypatch.setattr(vl, "dt", SimpleNamespace(UTC=UTC, datetime=SimpleNamespace(now=now)))
    _load_module(tmp_path, "b" * 40 + "\n", '{"live":true,"areas":[]}')
    assert _run_main(tmp_path, "a" * 40, ["/one", "/two", "/one"]) == 1
    assert calls == [UTC]
    queue = tmp_path / "queue"
    lines = [
        "installed bbbbbbbbbbbb is not main aaaaaaaaaaaa",
        "page /one is not in Brain",
        "page /two is not in Brain",
    ]
    assert json.loads((queue / "validation.json").read_text()) == {
        "ok": False,
        "installed": "b" * 40,
        "main": "a" * 40,
        "failures": lines,
    }
    for line in lines:
        path = queue / "heal" / f"{vl.signature(line)}.json"
        assert json.loads(path.read_text()) == vl.evidence(
            line, "b" * 40, "2026-03-01T01:02:03+00:00"
        )


@pytest.mark.parametrize("target", ["summary", "evidence"])
def test_failed_replace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str) -> None:
    """Preserve the old document and remove unique temporary files on both error paths."""
    _load_module(tmp_path, "a" * 40, '{"areas":[]}')
    queue = tmp_path / "queue"
    (queue / "heal").mkdir(parents=True)
    sig = vl.signature("page /one is not in Brain")
    summary = queue / "validation.json"
    dest = summary if target == "summary" else queue / "heal" / f"{sig}.json"
    dest.write_text('{"before":true}')
    previous = Path.replace
    attempts = []

    def fail(self, path):
        if path == dest:
            assert self.parent == dest.parent
            assert self != dest
            attempts.append(self.name)
            assert json.loads(self.read_text())
            raise OSError("no replace")
        return previous(self, path)

    monkeypatch.setattr(Path, "replace", fail)
    for _ in range(2):
        with pytest.raises(OSError, match="no replace"):
            _run_main(tmp_path, "a" * 40, ["/one"])
        assert dest.read_text() == '{"before":true}'
        assert {p for p in queue.rglob("*") if p.is_file()} == {dest, summary}
    assert len(set(attempts)) == 2
    if target == "evidence":
        assert json.loads(summary.read_text())["ok"] is False


def test_failed_write(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Simulate a full disk after starting a new document."""
    _load_module(tmp_path, "a" * 40, None)
    queue = tmp_path / "queue"
    queue.mkdir()
    old = queue / "validation.json"
    old.write_text("{}")

    def fail_write(data, stream):
        stream.write("{")
        raise OSError("full")

    monkeypatch.setattr(vl.json, "dump", fail_write)
    with pytest.raises(OSError, match="full"):
        _run_main(tmp_path, "a" * 40)
    assert list(queue.iterdir()) == [old]
    assert old.read_text() == "{}"


@pytest.mark.parametrize(
    "raw",
    [
        "[]",
        "{",
        "{}",
        '{"areas":42}',
        '{"areas":[null,{}]}',
        '{"areas":[{"path":"/x","status":"unknown"}]}',
        '{"live":false,"areas":[{"path":"/x","status":"built"}]}',
        '{"areas":[{"path":"/x","status":"built"},{"path":"/x","status":"not_built"}]}',
        '{"areas":[{"path":"/x","status":"built"}]}' + " " * 1_048_576,
    ],
)
def test_unproven_page_never_passes(tmp_path: Path, raw: str) -> None:
    """A corrupt or mock export cannot be used as evidence."""
    _load_module(tmp_path, "a" * 40, raw)
    assert _run_main(tmp_path, "a" * 40, ["/x"]) == 1
    report = json.loads((tmp_path / "queue" / "validation.json").read_text())
    assert report["ok"] is False
    assert len(report["failures"]) == 1


def test_invalid_installed_value_stays_out_of_reports(tmp_path: Path) -> None:
    """An arbitrary file is not a valid commit id."""
    _load_module(tmp_path, "private synthetic input", None)
    assert _run_main(tmp_path, "a" * 40) == 1
    for path in (tmp_path / "queue").rglob("*.json"):
        assert "private" not in path.read_text()
    assert json.loads((tmp_path / "queue" / "validation.json").read_text())["installed"] == ""


def test_no_writes_through_a_linked_evidence_directory(tmp_path: Path) -> None:
    """Do not follow an existing heal directory link to another location."""
    _load_module(tmp_path, None, None)
    queue = tmp_path / "queue"
    queue.mkdir()
    other = tmp_path / "other"
    other.mkdir()
    (queue / "heal").symlink_to(other)
    with pytest.raises(ValueError, match="linked"):
        _run_main(tmp_path, "a" * 40)
    assert not list(other.iterdir())


@pytest.mark.parametrize(
    ("sha", "page"), [("a" * 39, "/x"), ("g" * 40, "/x"), ("a" * 40, "/path?q=1")]
)
def test_invalid_targets(tmp_path: Path, sha: str, page: str) -> None:
    """Reject ambiguous commit references and paths carrying parameters."""
    _load_module(tmp_path, None, None)
    with pytest.raises(SystemExit) as error:
        _run_main(tmp_path, sha, [page])
    assert error.value.code == 2
    assert not list((tmp_path / "queue").iterdir())


def test_new_queue_and_missing_commit(tmp_path: Path) -> None:
    """The CLI creates a nested queue and saves an empty installed value when unknown."""
    _load_module(tmp_path, None, None)
    queue = tmp_path / "state" / "new"
    assert vl.main(["--queue", str(queue), "--main-sha", "a" * 40]) == 1
    assert json.loads((queue / "validation.json").read_text())["installed"] == ""


def test_required_arguments(tmp_path: Path) -> None:
    """Missing input should stop before looking for a real installation."""
    _load_module(tmp_path, None, None)
    for args in (["--queue", str(tmp_path)], ["--main-sha", "a" * 40]):
        with pytest.raises(SystemExit) as exc:
            vl.main(args)
        assert exc.value.code == 2
