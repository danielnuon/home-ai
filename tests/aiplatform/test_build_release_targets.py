"""Tests for build_evidence.release_targets: extracting deduplicated task IDs from a roadmap."""

import importlib
import json
import sys
from pathlib import Path

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"


def _load_build_evidence():
    """Load build_evidence from scripts/local-coder via importlib."""
    sys.path.insert(0, str(LOCAL_CODER))
    spec = importlib.util.spec_from_file_location(
        "build_evidence", LOCAL_CODER / "build_evidence.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["build_evidence"] = module
    spec.loader.exec_module(module)
    return module


def _write_json(path: Path, data) -> None:
    """Write JSON to a file, creating parents as needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def _write_bytes(path: Path, raw: bytes) -> None:
    """Write raw bytes to a file, creating parents as needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)


class TestReleaseTargetsMissingFile:
    """Tests for release_targets with a missing file."""

    def test_missing_file_returns_empty_set(self, tmp_path: Path) -> None:
        """A non-existent path yields an empty frozenset."""
        mod = _load_build_evidence()
        result = mod.release_targets(tmp_path / "no-such-file.json")
        assert result == frozenset()


class TestReleaseTargetsSymlink:
    """Tests for release_targets with a symlink."""

    def test_symlink_to_valid_data(self, tmp_path: Path) -> None:
        """A symlink pointing to valid data returns the task IDs."""
        mod = _load_build_evidence()
        target = tmp_path / "real.json"
        _write_json(
            target,
            {
                "roadmap": {
                    "version": 1,
                    "milestones": [
                        {"tasks": ["one", "x-2"]},
                        {"title": "Static"},
                        {"tasks": ["z"]},
                    ],
                }
            },
        )
        link = tmp_path / "link.json"
        link.symlink_to(target)
        result = mod.release_targets(link)
        assert result == frozenset({"one", "x-2", "z"})


class TestReleaseTargetsDirectory:
    """Tests for release_targets with a directory path."""

    def test_directory_path_returns_empty_set(self, tmp_path: Path) -> None:
        """A directory path yields an empty frozenset."""
        mod = _load_build_evidence()
        result = mod.release_targets(tmp_path / "adir")
        assert result == frozenset()


class TestReleaseTargetsCorruptJSON:
    """Tests for release_targets with corrupt JSON."""

    def test_corrupt_json_returns_empty_set(self, tmp_path: Path) -> None:
        """A file with invalid JSON yields an empty frozenset."""
        mod = _load_build_evidence()
        target = tmp_path / "corrupt.json"
        target.write_text("{ not json }", encoding="utf-8")
        result = mod.release_targets(target)
        assert result == frozenset()


class TestReleaseTargetsInvalidUTF8:
    """Tests for release_targets with invalid UTF-8."""

    def test_invalid_utf8_returns_empty_set(self, tmp_path: Path) -> None:
        """A file with invalid UTF-8 yields an empty frozenset."""
        mod = _load_build_evidence()
        target = tmp_path / "bad_utf8.json"
        _write_bytes(target, b"\xff\xfe\x00\x01")
        result = mod.release_targets(target)
        assert result == frozenset()


class TestReleaseTargetsValidShape:
    """Tests for release_targets with a valid roadmap shape."""

    def test_valid_roadmap_returns_deduped_ids(self, tmp_path: Path) -> None:
        """A valid roadmap returns exactly the deduplicated task IDs."""
        mod = _load_build_evidence()
        target = tmp_path / "valid.json"
        _write_json(
            target,
            {
                "roadmap": {
                    "version": 1,
                    "milestones": [
                        {"tasks": ["one", "x-2"]},
                        {"title": "Static"},
                        {"tasks": ["z"]},
                    ],
                }
            },
        )
        result = mod.release_targets(target)
        assert result == frozenset({"one", "x-2", "z"})

    def test_valid_roadmap_with_duplicate_tasks(self, tmp_path: Path) -> None:
        """Duplicate tasks within the same milestone are deduplicated."""
        mod = _load_build_evidence()
        target = tmp_path / "dup.json"
        _write_json(
            target,
            {
                "roadmap": {
                    "version": 1,
                    "milestones": [
                        {"tasks": ["a", "a", "b"]},
                        {"tasks": ["b", "c"]},
                    ],
                }
            },
        )
        result = mod.release_targets(target)
        assert result == frozenset({"a", "b", "c"})

    def test_valid_roadmap_large_file(self, tmp_path: Path) -> None:
        """A valid file over 262144 bytes still returns the task IDs."""
        mod = _load_build_evidence()
        target = tmp_path / "large.json"
        milestones = [{"tasks": ["a", "b"]}] * 1000
        _write_json(
            target,
            {
                "roadmap": {
                    "version": 1,
                    "milestones": milestones,
                }
            },
        )
        assert target.stat().st_size > 262144
        result = mod.release_targets(target)
        assert result == frozenset({"a", "b"})


class TestReleaseTargetsMissingRoadmap:
    """Tests for release_targets when roadmap is absent."""

    def test_no_roadmap_returns_empty_set(self, tmp_path: Path) -> None:
        """Absence of a roadmap key yields an empty frozenset."""
        mod = _load_build_evidence()
        target = tmp_path / "no_roadmap.json"
        _write_json(target, {"version": 1, "milestones": []})
        result = mod.release_targets(target)
        assert result == frozenset()


class TestReleaseTargetsVersionTrue:
    """Tests for release_targets when version is True."""

    def test_version_true_returns_empty_set(self, tmp_path: Path) -> None:
        """version as True (not 1) yields an empty frozenset."""
        mod = _load_build_evidence()
        target = tmp_path / "ver_true.json"
        _write_json(
            target,
            {
                "roadmap": {
                    "version": True,
                    "milestones": [{"tasks": ["a"]}],
                }
            },
        )
        result = mod.release_targets(target)
        assert result == frozenset()


class TestReleaseTargetsVersion2:
    """Tests for release_targets when version is 2."""

    def test_version_2_returns_empty_set(self, tmp_path: Path) -> None:
        """version 2 yields an empty frozenset."""
        mod = _load_build_evidence()
        target = tmp_path / "ver2.json"
        _write_json(
            target,
            {
                "roadmap": {
                    "version": 2,
                    "milestones": [{"tasks": ["a"]}],
                }
            },
        )
        result = mod.release_targets(target)
        assert result == frozenset()


class TestReleaseTargetsListTopLevel:
    """Tests for release_targets when top level is a list."""

    def test_list_as_top_level_returns_empty_set(self, tmp_path: Path) -> None:
        """A list as top-level value yields an empty frozenset."""
        mod = _load_build_evidence()
        target = tmp_path / "list_top.json"
        _write_json(target, [{"tasks": ["a"]}, {"tasks": ["b"]}])
        result = mod.release_targets(target)
        assert result == frozenset()


class TestReleaseTargetsNonListTasks:
    """Tests for release_targets when tasks is not a list."""

    def test_non_list_tasks_returns_empty_set(self, tmp_path: Path) -> None:
        """A non-list tasks value yields an empty frozenset."""
        mod = _load_build_evidence()
        target = tmp_path / "non_list_tasks.json"
        _write_json(
            target,
            {
                "roadmap": {
                    "version": 1,
                    "milestones": [{"tasks": "a"}],
                }
            },
        )
        result = mod.release_targets(target)
        assert result == frozenset()


class TestReleaseTargetsBadCharacters:
    """Tests for release_targets with bad characters in task IDs."""

    def test_bad_characters_in_task_id_returns_empty_set(self, tmp_path: Path) -> None:
        """Task IDs with bad characters yield an empty frozenset."""
        mod = _load_build_evidence()
        target = tmp_path / "bad_chars.json"
        _write_json(
            target,
            {
                "roadmap": {
                    "version": 1,
                    "milestones": [{"tasks": ["a b", "c@d"]}],
                }
            },
        )
        result = mod.release_targets(target)
        assert result == frozenset()


class TestReleaseTargetsOver64Chars:
    """Tests for release_targets with task IDs over 64 characters."""

    def test_over_64_chars_returns_empty_set(self, tmp_path: Path) -> None:
        """A task ID over 64 characters yields an empty frozenset."""
        mod = _load_build_evidence()
        target = tmp_path / "long_id.json"
        long_id = "a" * 65
        _write_json(
            target,
            {
                "roadmap": {
                    "version": 1,
                    "milestones": [{"tasks": [long_id]}],
                }
            },
        )
        result = mod.release_targets(target)
        assert result == frozenset()


class TestReleaseTargetsDuplicateAcrossRows:
    """Tests for release_targets with duplicate tasks across rows."""

    def test_duplicate_across_rows_returns_empty_set(self, tmp_path: Path) -> None:
        """Duplicate tracked tasks across rows yields an empty frozenset."""
        mod = _load_build_evidence()
        target = tmp_path / "dup_rows.json"
        _write_json(
            target,
            {
                "roadmap": {
                    "version": 1,
                    "milestones": [
                        {"tasks": ["a", "b"]},
                        {"tasks": ["b", "c"]},
                    ],
                }
            },
        )
        result = mod.release_targets(target)
        assert result == frozenset()


class TestReleaseTargets513IDs:
    """Tests for release_targets with 513 total IDs."""

    def test_513_total_ids_returns_empty_set(self, tmp_path: Path) -> None:
        """513 total IDs yields an empty frozenset."""
        mod = _load_build_evidence()
        target = tmp_path / "513.json"
        tasks = [f"id{i}" for i in range(513)]
        _write_json(
            target,
            {
                "roadmap": {
                    "version": 1,
                    "milestones": [{"tasks": tasks}],
                }
            },
        )
        result = mod.release_targets(target)
        assert result == frozenset()


class TestReleaseTargetsExactBoundary:
    """Tests for release_targets at exact boundary values."""

    def test_512_ids_returns_set(self, tmp_path: Path) -> None:
        """512 total IDs (the boundary) returns the set."""
        mod = _load_build_evidence()
        target = tmp_path / "512.json"
        tasks = [f"id{i}" for i in range(512)]
        _write_json(
            target,
            {
                "roadmap": {
                    "version": 1,
                    "milestones": [{"tasks": tasks}],
                }
            },
        )
        result = mod.release_targets(target)
        assert len(result) == 512

    def test_64_char_id_returns_set(self, tmp_path: Path) -> None:
        """A task ID of exactly 64 characters returns the set."""
        mod = _load_build_evidence()
        target = tmp_path / "exactly64.json"
        exactly_64 = "a" * 64
        _write_json(
            target,
            {
                "roadmap": {
                    "version": 1,
                    "milestones": [{"tasks": [exactly_64]}],
                }
            },
        )
        result = mod.release_targets(target)
        assert result == frozenset({exactly_64})
