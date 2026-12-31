"""Tests for replay_items: which work items are replays and where they start."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

import replay_items


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """An empty root folder."""
    return tmp_path


@pytest.fixture
def good_replay_file(root: Path, tmp_path: Path) -> Path:
    """A valid replay.json in a proper folder."""
    item = "replay-abc"
    work_dir = root / "work" / item
    work_dir.mkdir(parents=True)
    data = {"version": 1, "base": "0" * 40}
    (work_dir / replay_items.FILE).write_text(json.dumps(data), encoding="utf-8")
    return work_dir / replay_items.FILE


# is_replay tests


def test_is_replay_true() -> None:
    """'replay-bills' is a replay."""
    assert replay_items.is_replay("replay-bills") is True


def test_is_replay_idea() -> None:
    """'idea-1' is not a replay."""
    assert replay_items.is_replay("idea-1") is False


def test_is_replay_my_replay() -> None:
    """'my-replay-1' is not a replay."""
    assert replay_items.is_replay("my-replay-1") is False


def test_is_replay_uppercase() -> None:
    """'Replay-1' is not a replay."""
    assert replay_items.is_replay("Replay-1") is False


def test_is_replay_empty() -> None:
    """'' is not a replay."""
    assert replay_items.is_replay("") is False


def test_is_replay_none() -> None:
    """None is not a replay."""
    assert replay_items.is_replay(None) is False


def test_is_replay_int() -> None:
    """7 is not a replay."""
    assert replay_items.is_replay(7) is False


# start_ref tests


def test_start_ref_empty_task(root: Path) -> None:
    """{} gives 'origin/main'."""
    assert replay_items.start_ref(root, {}) == "origin/main"


def test_start_ref_none_work_item(root: Path) -> None:
    """work_item None gives 'origin/main'."""
    assert replay_items.start_ref(root, {"work_item": None}) == "origin/main"


def test_start_ref_idea(root: Path) -> None:
    """'idea-1' gives 'origin/main'."""
    assert replay_items.start_ref(root, {"work_item": "idea-1"}) == "origin/main"


def test_start_ref_idea_has_replay_json(root: Path, tmp_path: Path) -> None:
    """'idea-1' with a replay.json still gives 'origin/main'."""
    work_dir = root / "work" / "idea-1"
    work_dir.mkdir(parents=True)
    (work_dir / replay_items.FILE).write_text(
        json.dumps({"version": 1, "base": "0" * 40}), encoding="utf-8"
    )
    assert replay_items.start_ref(root, {"work_item": "idea-1"}) == "origin/main"


def test_start_ref_good_file(root: Path, good_replay_file: Path) -> None:
    """A good file gives its base."""
    result = replay_items.start_ref(root, {"work_item": "replay-abc"})
    assert result == "0" * 40


# UNUSABLE cases


def test_start_ref_no_folder(root: Path) -> None:
    """No folder gives UNUSABLE."""
    assert replay_items.start_ref(root, {"work_item": "replay-abc"}) == replay_items.UNUSABLE


def test_start_ref_no_file(root: Path) -> None:
    """No file gives UNUSABLE."""
    work_dir = root / "work" / "replay-abc"
    work_dir.mkdir(parents=True)
    assert replay_items.start_ref(root, {"work_item": "replay-abc"}) == replay_items.UNUSABLE


def test_start_ref_invalid_json(root: Path) -> None:
    """'{' gives UNUSABLE."""
    work_dir = root / "work" / "replay-abc"
    work_dir.mkdir(parents=True)
    (work_dir / replay_items.FILE).write_text("{", encoding="utf-8")
    assert replay_items.start_ref(root, {"work_item": "replay-abc"}) == replay_items.UNUSABLE


def test_start_ref_json_list(root: Path) -> None:
    """A JSON list gives UNUSABLE."""
    work_dir = root / "work" / "replay-abc"
    work_dir.mkdir(parents=True)
    (work_dir / replay_items.FILE).write_text("[1, 2]", encoding="utf-8")
    assert replay_items.start_ref(root, {"work_item": "replay-abc"}) == replay_items.UNUSABLE


def test_start_ref_version_2(root: Path) -> None:
    """version 2 gives UNUSABLE."""
    work_dir = root / "work" / "replay-abc"
    work_dir.mkdir(parents=True)
    (work_dir / replay_items.FILE).write_text(
        json.dumps({"version": 2, "base": "0" * 40}), encoding="utf-8"
    )
    assert replay_items.start_ref(root, {"work_item": "replay-abc"}) == replay_items.UNUSABLE


def test_start_ref_extra_key(root: Path) -> None:
    """An extra key gives UNUSABLE."""
    work_dir = root / "work" / "replay-abc"
    work_dir.mkdir(parents=True)
    (work_dir / replay_items.FILE).write_text(
        json.dumps({"version": 1, "base": "0" * 40, "extra": True}), encoding="utf-8"
    )
    assert replay_items.start_ref(root, {"work_item": "replay-abc"}) == replay_items.UNUSABLE


def test_start_ref_base_none(root: Path) -> None:
    """base None gives UNUSABLE."""
    work_dir = root / "work" / "replay-abc"
    work_dir.mkdir(parents=True)
    (work_dir / replay_items.FILE).write_text(
        json.dumps({"version": 1, "base": None}), encoding="utf-8"
    )
    assert replay_items.start_ref(root, {"work_item": "replay-abc"}) == replay_items.UNUSABLE


def test_start_ref_39_chars(root: Path) -> None:
    """39 characters gives UNUSABLE."""
    work_dir = root / "work" / "replay-abc"
    work_dir.mkdir(parents=True)
    (work_dir / replay_items.FILE).write_text(
        json.dumps({"version": 1, "base": "0" * 39}), encoding="utf-8"
    )
    assert replay_items.start_ref(root, {"work_item": "replay-abc"}) == replay_items.UNUSABLE


def test_start_ref_upper_case(root: Path) -> None:
    """Upper case gives UNUSABLE."""
    work_dir = root / "work" / "replay-abc"
    work_dir.mkdir(parents=True)
    (work_dir / replay_items.FILE).write_text(
        json.dumps({"version": 1, "base": "0" * 39 + "A"}), encoding="utf-8"
    )
    assert replay_items.start_ref(root, {"work_item": "replay-abc"}) == replay_items.UNUSABLE


def test_start_ref_base_with_newline(root: Path) -> None:
    """A base with a newline at the end gives UNUSABLE."""
    work_dir = root / "work" / "replay-abc"
    work_dir.mkdir(parents=True)
    (work_dir / replay_items.FILE).write_text(
        json.dumps({"version": 1, "base": "0" * 40 + "\n"}), encoding="utf-8"
    )
    assert replay_items.start_ref(root, {"work_item": "replay-abc"}) == replay_items.UNUSABLE


def test_start_ref_bytes_ff(root: Path) -> None:
    r"""bytes b'\xff' gives UNUSABLE."""
    work_dir = root / "work" / "replay-abc"
    work_dir.mkdir(parents=True)
    (work_dir / replay_items.FILE).write_bytes(b"\xff")
    assert replay_items.start_ref(root, {"work_item": "replay-abc"}) == replay_items.UNUSABLE


def test_start_ref_too_large(root: Path) -> None:
    """A good object followed by 1,000 spaces gives UNUSABLE (exceeds MAX_CHARS)."""
    work_dir = root / "work" / "replay-abc"
    work_dir.mkdir(parents=True)
    good = json.dumps({"version": 1, "base": "0" * 40})
    (work_dir / replay_items.FILE).write_text(good + " " * 1000, encoding="utf-8")
    assert replay_items.start_ref(root, {"work_item": "replay-abc"}) == replay_items.UNUSABLE


def test_start_ref_symlink_file(root: Path, tmp_path: Path) -> None:
    """replay.json as a link to a good file gives UNUSABLE."""
    real_dir = tmp_path / "real"
    real_dir.mkdir()
    real_file = real_dir / replay_items.FILE
    real_file.write_text(json.dumps({"version": 1, "base": "0" * 40}), encoding="utf-8")
    work_dir = root / "work" / "replay-abc"
    work_dir.mkdir(parents=True)
    (work_dir / replay_items.FILE).symlink_to(real_file)
    assert replay_items.start_ref(root, {"work_item": "replay-abc"}) == replay_items.UNUSABLE


def test_start_ref_symlink_folder(root: Path, tmp_path: Path) -> None:
    """The item folder as a link to a good folder gives UNUSABLE."""
    real_dir = tmp_path / "real"
    real_dir.mkdir()
    real_file = real_dir / replay_items.FILE
    real_file.write_text(json.dumps({"version": 1, "base": "0" * 40}), encoding="utf-8")
    work_dir = root / "work" / "replay-abc"
    (root / "work").mkdir()
    work_dir.symlink_to(real_dir)
    assert replay_items.start_ref(root, {"work_item": "replay-abc"}) == replay_items.UNUSABLE
