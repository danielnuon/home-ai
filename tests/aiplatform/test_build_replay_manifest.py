"""Tests for the build-replays.json manifest of pinned CLI and planner replay cases."""

import hashlib
import json
import tempfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
MANIFEST_PATH = REPO_ROOT / "docs" / "work" / "phase-0b" / "build-replays.json"

EXPECTED_IDS = [
    "mp1-brake",
    "me1-memory-note",
    "vd1-parse-verdict",
    "mu1-changed-lines",
    "oc1-occupancy-sample",
    "mp3-revert-plan",
    "dc2-weakened-tests",
    "bp1-bench-summarize",
    "mb1-batch-driver-step",
    "rj1-review-spec",
]


@pytest.fixture()
def manifest():
    """Load and return the build-replays.json data."""
    with open(MANIFEST_PATH, encoding="utf-8") as fh:
        return json.loads(fh.read())


def test_manifest_has_ten_entries(manifest):
    """Assert the manifest contains exactly 10 entries."""
    assert len(manifest) == 10


def test_manifest_ids_in_expected_order(manifest):
    """Assert the task ids appear in the exact expected order."""
    ids = [entry[0] for entry in manifest]
    assert ids == EXPECTED_IDS


def test_manifest_ids_are_unique(manifest):
    """Assert all task ids in the manifest are unique."""
    ids = [entry[0] for entry in manifest]
    assert len(ids) == len(set(ids))


def test_manifest_hex_fields_are_lowercase_full_hex(manifest):
    """Assert hex fields are lowercase full hex of correct lengths."""
    for entry in manifest:
        task_id, base_commit, merged_commit, spec_sha = entry
        for label, value in (
            ("base_commit", base_commit),
            ("merged_commit", merged_commit),
        ):
            assert isinstance(value, str), f"{task_id}.{label} is not a string"
            assert len(value) == 40, f"{task_id}.{label} length is {len(value)}, expected 40"
            assert value == value.lower(), f"{task_id}.{label} is not lowercase"
            int(value, 16)  # raises if not valid hex
        assert isinstance(spec_sha, str), f"{task_id}.spec_sha is not a string"
        assert len(spec_sha) == 64, f"{task_id}.spec_sha length is {len(spec_sha)}, expected 64"
        assert spec_sha == spec_sha.lower(), f"{task_id}.spec_sha is not lowercase"
        int(spec_sha, 16)  # raises if not valid hex


def test_base_different_from_merged(manifest):
    """Assert base_commit differs from merged_reference_commit for every entry."""
    for entry in manifest:
        task_id, base_commit, merged_commit, _ = entry
        assert base_commit != merged_commit, (
            f"{task_id}: base_commit equals merged_reference_commit"
        )


def test_manifest_spec_digests_match_task_files(manifest):
    """Assert spec digests match task file sha256."""
    for entry in manifest:
        task_id, _base, _merged, expected_sha = entry
        task_path = REPO_ROOT / "scripts" / "local-coder" / "tasks" / f"{task_id}.md"
        with open(task_path, "rb") as fh:
            actual_sha = hashlib.sha256(fh.read()).hexdigest()
        assert actual_sha == expected_sha, (
            f"{task_id}: digest mismatch {actual_sha} != {expected_sha}"
        )


def test_first_five_specs_have_no_depends_on(manifest):
    """Assert the first five CLI specs contain no depends_on line."""
    for entry in manifest[:5]:
        task_id = entry[0]
        task_path = REPO_ROOT / "scripts" / "local-coder" / "tasks" / f"{task_id}.md"
        with open(task_path, encoding="utf-8") as fh:
            content = fh.read()
        for line in content.splitlines():
            stripped = line.strip()
            assert not stripped.startswith("depends_on"), (
                f"{task_id}: found depends_on line: {stripped}"
            )


def test_manifest_data_written_to_temp_file(manifest):
    """Write manifest data to a temp file and verify it round-trips."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as tmp:
        json.dump(manifest, tmp)
        tmp_path = tmp.name
    with open(tmp_path, encoding="utf-8") as fh:
        roundtrip = json.loads(fh.read())
    assert roundtrip == manifest
    Path(tmp_path).unlink()
