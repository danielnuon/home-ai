"""Test that factory_items joins with available_update across the 30-change preview limit."""

import importlib
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
release_scope = importlib.import_module("release_scope")

from control_center.backends.gate.releases import available_update

# 64 unique 40-hex SHAs, newest first (positions 0-63)
SHAS: list[str] = [f"{'a' * 36}{i:04x}" for i in range(64)]
POS_0, POS_29, POS_30, POS_63 = SHAS[0], SHAS[29], SHAS[30], SHAS[63]

ITEM_0 = "item-alpha"
ITEM_29 = "item-beta"
ITEM_30 = "item-gamma"
ITEM_63 = "item-delta"


def test_full_span_card_across_30_change_limit() -> None:
    """Sixty-four SHAs, thirty changes, four factory rows with cross-paired audits."""
    # Out-of-order merge triples for positions 0, 29, 30, 63 (R0/R1/R2 represented)
    merges: list[tuple[str, str, str]] = [
        (POS_63, ITEM_63, "R0"),
        (POS_30, ITEM_30, "R2"),
        (POS_0, ITEM_0, "R0"),
        (POS_29, ITEM_29, "R1"),
    ]
    # One extra valid merge outside the span
    merges.append(("b" * 40, "item-omega", "R1"))

    # Audit exactly two matching pairs; cross-paired for the other two
    audit_set: set[tuple[str, str]] = {
        (POS_0, ITEM_0),
        (POS_29, ITEM_29),
        (POS_30, ITEM_63),
        (POS_63, ITEM_30),
    }

    # Changes: first 30 SHAs only; one title mentions unrelated factory id
    changes: list[dict[str, Any]] = [
        {"commit": sha, "title": f"Change at position {i}"} for i, sha in enumerate(SHAS[:30])
    ]
    changes[15] = {"commit": SHAS[15], "title": "Fix unrelated factory id xyz-789"}

    # One-shot generator over the full SHA list
    commits_gen = (sha for sha in SHAS)
    factory_rows = release_scope.factory_items(commits_gen, iter(merges), audit_set)

    # Pass factory_items output to available_update
    data: dict[str, Any] = {
        "update": {
            "commit": SHAS[0],
            "behind": 64,
            "changes": changes,
            "factory_items": factory_rows,
            "version": "2026.1.0",
            "files": 100,
            "services": [],
            "desk_only": [],
        }
    }
    result = available_update(data)
    assert result is not None

    # Assert four rows in span order with exact flags, including beyond the limit
    expected: list[tuple[str, str, str, bool]] = [
        (ITEM_0, POS_0, "R0", True),
        (ITEM_29, POS_29, "R1", True),
        (ITEM_30, POS_30, "R2", False),
        (ITEM_63, POS_63, "R0", False),
    ]
    actual = [(fi.item, fi.commit, fi.risk, fi.audited) for fi in result.factory_items]
    assert actual == expected
    assert len(result.changes) == 30
    assert result.behind == 64
