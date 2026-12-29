"""Tests for build_evidence.release_targets: extracting deduplicated task IDs from a roadmap."""

import importlib
import json
import sys
from pathlib import Path

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"


def _load_build_evidence():
    """Load build_evidence from scripts/local-coder via importlib."""
    if str(LOCAL_CODER) not in sys.path:
        sys.path.append(str(LOCAL_CODER))
    return importlib.import_module("build_evidence")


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
        """A symlink pointing to valid data returns an empty frozenset."""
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
        assert result == frozenset()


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
        """Duplicate tasks within the same milestone are rejected."""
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
        assert result == frozenset()

    def test_valid_roadmap_large_file(self, tmp_path: Path) -> None:
        """A valid file at exactly 262144 bytes returns the task IDs."""
        mod = _load_build_evidence()
        target = tmp_path / "exact_262144.json"
        payload = json.dumps(
            {"roadmap": {"version": 1, "milestones": [{"tasks": ["a", "b"]}]}}
        ).encode("utf-8")
        padding = b" " * (262144 - len(payload))
        _write_bytes(target, payload + padding)
        assert target.stat().st_size == 262144
        result = mod.release_targets(target)
        assert result == frozenset({"a", "b"})

    def test_valid_roadmap_over_large_file(self, tmp_path: Path) -> None:
        """A valid file over 262144 bytes returns an empty frozenset."""
        mod = _load_build_evidence()
        target = tmp_path / "over_262144.json"
        payload = json.dumps(
            {"roadmap": {"version": 1, "milestones": [{"tasks": ["a", "b"]}]}}
        ).encode("utf-8")
        padding = b" " * (262144 - len(payload))
        _write_bytes(target, payload + padding + b" ")
        assert target.stat().st_size == 262145
        result = mod.release_targets(target)
        assert result == frozenset()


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
        _write_json(target, [{"tasks": ["a"]}])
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


class TestReleaseTargetsDuplicateJsonField:
    """Tests for release_targets with duplicate JSON fields."""

    def test_duplicate_json_field_returns_empty_set(self, tmp_path: Path) -> None:
        """A JSON file with duplicate keys yields an empty frozenset."""
        mod = _load_build_evidence()
        target = tmp_path / "dup_field.json"
        target.write_text(
            '{"roadmap":{"version":1,"milestones":[{"tasks":["a"],"tasks":["b"]}]}}',
            encoding="utf-8",
        )
        result = mod.release_targets(target)
        assert result == frozenset()

    def test_distinct_milestones_returns_expected_tasks(self, tmp_path: Path) -> None:
        """Two distinct milestone rows with unique tasks are returned."""
        mod = _load_build_evidence()
        target = tmp_path / "distinct_milestones.json"
        target.write_text(
            '{"roadmap": {"version": 1, "milestones": [{"tasks": ["a"]}, {"tasks": ["b"]}]}}',
            encoding="utf-8",
        )
        result = mod.release_targets(target)
        assert result == frozenset({"a", "b"})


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
