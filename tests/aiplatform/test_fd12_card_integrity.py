"""Test card integrity: factory_items join with available_update end-to-end."""

import importlib
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
release_scope = importlib.import_module("release_scope")

from control_center.backends.gate.releases import available_update


def test_card_integrity() -> None:
    """35 ledger triples, 30 preview changes, corruption at row 35."""
    commits = [f"{i:040x}" for i in range(1, 36)]
    merges = [(c, f"item-{i:02d}", "R0") for i, c in enumerate(commits)]
    merges = merges[17:] + merges[:17]
    audits: set[tuple[str, str]] = set()

    result = release_scope.factory_items(commits, merges, audits)
    assert len(result) == 35
    expected = [(f"item-{i:02d}", commits[i], "R0", False) for i in range(35)]
    assert [(r["item"], r["commit"], r["risk"], r["audited"]) for r in result] == expected

    rows = [
        {"item": r["item"], "risk": r["risk"], "audited": r["audited"], "commit": r["commit"]}
        for r in result
    ]
    changes = [{"commit": commits[i], "title": f"Change {i}"} for i in range(30)]
    newest = commits[0]
    data: dict[str, Any] = {
        "update": {
            "commit": newest,
            "changes": changes,
            "factory_items": rows,
            "behind": 35,
            "files": 17,
            "desk_only": ["policy"],
        }
    }
    update = available_update(data)
    assert update is not None
    assert [row.commit for row in update.changes] == commits[:30]
    assert [(r.item, r.commit, r.risk, r.audited) for r in update.factory_items] == expected
    assert update.needs_desk is True
    assert update.desk_command != ""
    assert newest in update.desk_command
    assert update.desk_account == "deskadmin with the owner account also logged in"

    for corrupt_row in [
        dict(rows[34], audited="true"),
        dict(rows[34], commit=rows[0]["commit"]),
        dict(rows[34], item=rows[0]["item"]),
    ]:
        bad_rows = [*rows[:34], corrupt_row]
        bad_data = {"update": {**data["update"], "factory_items": bad_rows}}
        bad_update = available_update(bad_data)
        assert bad_update is not None
        assert bad_update.factory_items == []
        assert bad_update.model_dump(exclude={"factory_items"}) == update.model_dump(
            exclude={"factory_items"}
        )

    orig = available_update(data)
    assert orig is not None
    assert len(orig.factory_items) == 35
