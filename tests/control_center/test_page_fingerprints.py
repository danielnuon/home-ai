"""No sample data reaches the installed Brain (decision 222, guard of decision 250).

Sample values are collected from the mock world's answers: fixture ids (RR-0044, WI-0031) and
titles of four or more words. Then Brain runs as on the mini (gate, ops daemon on a real socket,
the engine) and every GET that answers must hold none of them. This caught RR-0044 on 12-11.
"""

import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.control_center.test_live_data import _get_paths
from tests.control_center.test_ops_live import ops_brain, ops_dir  # noqa: F401 a fixture

API = "/api/v1"
FIXTURE_ID = re.compile(r"\b[A-Z]{1,4}-\d{3,}\b")
TEXT_KEYS = frozenset({"title", "name", "summary", "doing", "meta", "detail"})

SCHEDULE = Path(__file__).resolve().parents[2] / "config" / "schedule.yaml"
SHARED = frozenset(job["name"] for job in json.loads(SCHEDULE.read_text())["jobs"]) | {
    # The paid offsite switch's what-if card on Backups, every line marked simulated or estimate.
    "Families that would use it",
    "Requests sent to cloud",
    "S3-compatible · cap $0",
}
"""Values the mock world and the installed Brain both show because they come from configuration,
each with where it comes from. Keep this short: anything here is not checked."""


def _strings(value: Any, key: str = "") -> Iterator[tuple[str, str]]:
    """Every (key, string) in a JSON answer."""
    if isinstance(value, dict):
        for k, v in value.items():
            yield from _strings(v, k)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item, key)
    elif isinstance(value, str):
        yield key, value


def _fingerprints(answer: Any) -> set[str]:
    found: set[str] = set()
    for key, text in _strings(answer):
        found |= set(FIXTURE_ID.findall(text))
        if key in TEXT_KEYS and len(text.split()) >= 4:
            found.add(text)
    return found


def test_no_sample_value_reaches_the_installed_brain(
    client: TestClient,
    ops_dir: Path,  # noqa: F811 the fixture imported above
) -> None:
    """Every sample id and title is absent from the live answers on the mini's composition."""
    sample: set[str] = set()
    for path in _get_paths(client):
        answer = client.get(f"{API}{path}")
        if answer.status_code == 200:
            sample |= _fingerprints(answer.json())
    assert len(sample) > 100  # the mock world is full of them; the scan is not vacuous
    with ops_brain(ops_dir, engine="standin") as live:
        leaks: dict[str, set[str]] = {}
        for path in _get_paths(live):
            if path == "/build-progress":  # the same real file in both worlds (decision 249)
                continue
            answer = live.get(f"{API}{path}")
            if answer.status_code != 200:
                continue
            found = (_fingerprints(answer.json()) & sample) - SHARED
            if found:
                leaks[path] = found
    assert leaks == {}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ({"id": "RR-0044", "title": "Reminder schedule"}, {"RR-0044"}),
        ({"title": "Renew the passport before May"}, {"Renew the passport before May"}),
        ({"label": "Renew the passport before May"}, set()),
    ],
)
def test_fingerprints_pick_ids_and_long_titles(text: Any, expected: set[str]) -> None:
    """Ids anywhere; long text only under the keys that carry titles."""
    assert _fingerprints(text) == expected
