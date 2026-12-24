"""Each occupancy sample is its own line of JSON."""

import json

from tests.aiplatform.test_queue_occupancy_log import tq


def test_two_samples_are_two_lines(tmp_path):
    """Two samples give two lines that each parse on their own."""
    q = tq.Queue(tmp_path / "q")
    tq._log_occupancy(q, 0, [])
    tq._log_occupancy(q, 1, [])
    lines = (q.root / "occupancy.jsonl").read_text().splitlines()
    assert [json.loads(line)["running"] for line in lines] == [0, 1]
