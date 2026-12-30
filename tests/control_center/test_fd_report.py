"""Tests for factory items in the watcher report through available_update.

Exercises available_update with synthetic data including factory_items, validates
that factory items are passed through unchanged, and confirms desk metadata is
independent of factory_items content.
"""

from typing import Any

from control_center.backends.gate.releases import available_update


def _make_data(
    *,
    commit: str = "a" * 40,
    desk_only: list[str] | None = None,
    factory_items: list[dict[str, Any]] | None = None,
    changes: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """A synthetic update dict with factory_items and optional desk_only."""
    update: dict[str, Any] = {
        "commit": commit,
        "behind": 3,
        "desk_only": desk_only if desk_only is not None else ["rule"],
    }
    if factory_items is not None:
        update["factory_items"] = factory_items
    if changes is not None:
        update["changes"] = changes
    return {"update": update}


def _make_factory_row(
    item: str,
    risk: str,
    audited: bool,
    commit: str,
) -> dict[str, Any]:
    """Build a single factory item row dict."""
    return {
        "item": item,
        "risk": risk,
        "audited": audited,
        "commit": commit,
    }


def test_factory_items_passed_through_two_rows() -> None:
    """Two valid rows with different ids, risks, audits and commits are returned unchanged."""
    rows = [
        _make_factory_row(
            item="alpha-one",
            risk="R0",
            audited=True,
            commit="a" * 40,
        ),
        _make_factory_row(
            item="beta-two",
            risk="R1",
            audited=False,
            commit="b" * 40,
        ),
    ]
    data = _make_data(factory_items=rows)
    result = available_update(data)
    assert result is not None
    assert len(result.factory_items) == 2
    for idx, row in enumerate(rows):
        expected = row
        actual = result.factory_items[idx].model_dump()
        assert actual == expected


def test_factory_items_order_preserved() -> None:
    """Factory items appear in release order unchanged even without changes[]."""
    rows = [
        _make_factory_row(
            item="gamma-zero",
            risk="R2",
            audited=True,
            commit="c" * 40,
        ),
        _make_factory_row(
            item="delta-one",
            risk="R0",
            audited=False,
            commit="d" * 40,
        ),
    ]
    data = _make_data(factory_items=rows, changes=[])
    result = available_update(data)
    assert result is not None
    assert len(result.factory_items) == 2
    assert result.factory_items[0].item == "gamma-zero"
    assert result.factory_items[1].item == "delta-one"


def test_factory_items_with_desk_only() -> None:
    """Factory items are present when desk_only is set."""
    rows = [
        _make_factory_row(
            item="epsilon-a",
            risk="R1",
            audited=True,
            commit="e" * 40,
        ),
    ]
    data = _make_data(factory_items=rows, desk_only=["config.yaml"])
    result = available_update(data)
    assert result is not None
    assert len(result.factory_items) == 1
    assert result.factory_items[0].model_dump() == rows[0]
    assert result.needs_desk is True
    assert result.desk_reasons == ["config.yaml"]


def test_factory_items_without_desk_only() -> None:
    """Factory items are present even when desk_only is not set."""
    rows = [
        _make_factory_row(
            item="zeta-b",
            risk="R0",
            audited=False,
            commit="f" * 40,
        ),
    ]
    data = _make_data(factory_items=rows, desk_only=[])
    result = available_update(data)
    assert result is not None
    assert len(result.factory_items) == 1
    assert result.factory_items[0].model_dump() == rows[0]
    assert result.needs_desk is False


def test_desk_baseline_matches_with_no_factory_items() -> None:
    """Known desk fields equal baseline with no factory_items."""
    baseline_data = _make_data(factory_items=[])
    baseline = available_update(baseline_data)
    assert baseline is not None
    baseline_dump = baseline.model_dump()

    with_factory_data = _make_data(
        factory_items=[
            _make_factory_row(
                item="baseline-item",
                risk="R0",
                audited=True,
                commit="g" * 40,
            ),
        ],
    )
    with_factory = available_update(with_factory_data)
    assert with_factory is not None
    with_factory_dump = with_factory.model_dump()

    for key in ("desk_command", "desk_account", "needs_desk", "desk_reasons"):
        assert baseline_dump[key] == with_factory_dump[key]


def test_legacy_report_empty_factory_items() -> None:
    """The legacy report (no factory_items key) has an empty list."""
    data = _make_data(factory_items=None)
    result = available_update(data)
    assert result is not None
    assert result.factory_items == []


def test_52_rows_truncated_changes() -> None:
    """52 unique rows with just the first change listed: factory items not truncated."""
    rows = [
        _make_factory_row(
            item=f"item-{i:03d}",
            risk=f"R{i % 3}",
            audited=bool(i % 2),
            commit=f"{i + 1:040x}",
        )
        for i in range(52)
    ]
    changes = [
        {
            "commit": "a" * 40,
            "title": "First change",
            "number": 1,
        }
    ]
    data = _make_data(factory_items=rows, changes=changes)
    result = available_update(data)
    assert result is not None
    assert len(result.factory_items) == 52
    for idx, row in enumerate(rows):
        actual = result.factory_items[idx].model_dump()
        assert actual == row


def test_factory_items_not_in_input_data() -> None:
    """No mutation of input data: rows in input remain unchanged after call."""
    original_rows = [
        _make_factory_row(
            item="immutable-a",
            risk="R0",
            audited=True,
            commit="a" * 40,
        ),
        _make_factory_row(
            item="immutable-b",
            risk="R1",
            audited=False,
            commit="b" * 40,
        ),
    ]
    data = _make_data(factory_items=original_rows)
    import copy

    original_copy = copy.deepcopy(original_rows)
    _ = available_update(data)
    assert data["update"]["factory_items"] == original_copy


def test_factory_items_model_dump_comparison() -> None:
    """Each factory item model_dump() matches the input row exactly."""
    rows = [
        _make_factory_row(
            item="compare-one",
            risk="R2",
            audited=True,
            commit="c" * 40,
        ),
        _make_factory_row(
            item="compare-two",
            risk="R0",
            audited=False,
            commit="d" * 40,
        ),
        _make_factory_row(
            item="compare-three",
            risk="R1",
            audited=True,
            commit="e" * 40,
        ),
    ]
    data = _make_data(factory_items=rows)
    result = available_update(data)
    assert result is not None
    assert len(result.factory_items) == 3
    for idx, row in enumerate(rows):
        factory_item = result.factory_items[idx]
        assert factory_item.model_dump() == row
