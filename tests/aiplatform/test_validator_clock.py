"""Tests that real validator failures carry their invocation time."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from tests.aiplatform.test_factory_validator_main import _load_module, _run_main


def test_evidence_time_within_window(tmp_path: Path) -> None:
    """Validator evidence files carry the invocation time within the before/after window."""
    before = datetime.now(UTC)
    _load_module(
        tmp_path,
        commit="a" * 40,
        build_export='{"areas": []}',
    )
    exit_code = _run_main(
        tmp_path,
        main_sha="b" * 40,
        pages=["/absent1", "/absent2"],
    )
    after = datetime.now(UTC)

    assert exit_code == 1

    heal_dir = tmp_path / "queue" / "heal"
    evidence_files = list(heal_dir.glob("*.json"))
    assert len(evidence_files) >= 2

    for evidence_file in evidence_files:
        obj = json.loads(evidence_file.read_text())
        time_str = obj["time"]
        ts = datetime.fromisoformat(time_str)
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=UTC)
        assert ts >= before - timedelta(seconds=1)
        assert ts <= after + timedelta(seconds=1)
