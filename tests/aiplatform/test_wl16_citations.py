"""Tests for Rounds with capped sources and renumbering (wl16)."""

import json
from datetime import date
from typing import Any

from aiplatform.web_lookup.rounds import Rounds

TODAY = date(2026, 1, 1)


def _make_writer() -> list[str]:
    """Return a list used as a mutable counter for write calls."""
    return []


def _build_writer(counter: list[str]) -> Any:
    """Build a write callback that returns search queries, then stops."""
    call_index = [0]
    queries = ["oak", "oak2"]

    def write(prompts: list[dict[str, str]]) -> str:
        call_index[0] += 1
        idx = min(call_index[0] - 1, len(queries) - 1)
        if idx < len(queries):
            return json.dumps(
                {
                    "kind": "search",
                    "query": queries[idx],
                    "when": "any",
                    "near_home": False,
                }
            )
        return json.dumps({"kind": "none"})

    return write


def _build_call(pages_list: list[list[dict[str, Any]]]) -> Any:
    """Build a call callback that returns daemon pages for each search round."""
    round_index = [0]

    def call(msg: dict[str, Any]) -> dict[str, Any]:
        if msg.get("op") == "search":
            idx = min(round_index[0], len(pages_list) - 1)
            round_index[0] += 1
            return {
                "ok": True,
                "sent": msg.get("query", "oak"),
                "pages": pages_list[idx],
            }
        return {}

    return call


def _build_reader(points_list: list[list[dict[str, Any]]], settled_list: list[bool]) -> Any:
    """Build a reader callback that returns points and settled status."""
    round_index = [0]

    def reader(prompts: list[dict[str, str]]) -> str:
        idx = min(round_index[0], len(points_list) - 1)
        round_index[0] += 1
        return json.dumps(
            {
                "answer": "tree facts",
                "points": points_list[idx],
                "steering": False,
                "settled": settled_list[idx],
                "open": [],
            }
        )

    return reader


def _make_pages(base_url: str, count: int) -> list[dict[str, Any]]:
    """Create page dicts for a search round."""
    pages = []
    for i in range(count):
        pages.append(
            {
                "url": f"https://site.example/{base_url}/page{i}",
                "title": f"Page {i}",
                "text": f"Point text {i + 1 + (5 if base_url == 'b' else 0)} about trees",
            }
        )
    return pages


def _make_points(count: int, offset: int = 0) -> list[dict[str, Any]]:
    """Create point dicts with distinct text per point, sources 1 to count."""
    points = []
    for i in range(count):
        points.append(
            {
                "text": f"Point text {i + 1 + offset} about trees",
                "source": i + 1,
            }
        )
    return points


def _clock() -> Any:
    """A clock that returns fixed values to avoid BUDGET_S issues."""
    t = [0.0]

    def clock() -> float:
        return t[0]

    return clock


def test_two_rounds_eight_sources_renumbered() -> None:
    """Two search rounds with five pages each, capped to eight sources."""
    counter: list[str] = []
    write = _build_writer(counter)

    round1_pages = _make_pages("a", 5)
    round2_pages = _make_pages("b", 5)
    call = _build_call([round1_pages, round2_pages])

    round1_points = _make_points(5)
    round2_points = _make_points(5, offset=5)
    reader = _build_reader([round1_points, round2_points], [False, True])
    clock = _clock()

    result = Rounds(write, reader, call, clock).run(["tree question"], [], TODAY)

    assert len(result.points) == 8
    assert len(result.urls) == 8
    assert result.settled is True
    assert result.searched == ("oak", "oak2")

    # Sources renumbered 1 through 8
    for i, point in enumerate(result.points):
        assert point.source == i + 1

    # Text matched in order
    for i, point in enumerate(result.points):
        assert point.text == f"Point text {i + 1} about trees"

    # No point or URL from the last two (pages 9 and 10, indices 8 and 9)
    expected_urls = set()
    for base in ("a",):
        for j in range(5):
            expected_urls.add(f"https://site.example/{base}/page{j}")
    for base in ("b",):
        for j in range(3):
            expected_urls.add(f"https://site.example/{base}/page{j}")

    assert set(result.urls) == expected_urls
    assert len(set(result.urls)) == 8


def test_empty_points_five_urls_no_points() -> None:
    """Empty points both rounds require only the first five URLs and no points."""
    counter: list[str] = []
    write = _build_writer(counter)

    round1_pages = _make_pages("a", 5)
    round2_pages = _make_pages("b", 5)
    call = _build_call([round1_pages, round2_pages])

    reader = _build_reader([[], []], [False, True])
    clock = _clock()

    result = Rounds(write, reader, call, clock).run(["tree question"], [], TODAY)

    assert len(result.points) == 0
    assert len(result.urls) == 5
    assert result.settled is True
    assert result.searched == ("oak", "oak2")

    # Only first five URLs (from round 1)
    expected_urls = set()
    for j in range(5):
        expected_urls.add(f"https://site.example/a/page{j}")
    assert set(result.urls) == expected_urls
    assert len(set(result.urls)) == 5
