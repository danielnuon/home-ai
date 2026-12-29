"""Tests for refusing ambiguous factory audit claims while keeping desk instructions available."""

from control_center.backends.gate.releases import available_update


def _make_data(
    *,
    factory_items: list | None = None,
    commit: str = "a" * 40,
    desk_only: list[str] | None = None,
    behind: int = 3,
    version: str = "2026.1.0",
) -> dict:
    """Build a synthetic data dict for available_update."""
    data: dict = {
        "update": {
            "commit": commit,
            "desk_only": desk_only or [],
            "behind": behind,
            "version": version,
            "services": [],
            "files": 0,
            "changes": [],
        }
    }
    if factory_items is not None:
        data["update"]["factory_items"] = factory_items
    return data


def _valid_item(
    item: str = "alpha",
    risk: str = "R0",
    audited: bool = True,
    commit: str | None = None,
) -> dict:
    """Return a valid FactoryItem dict."""
    if commit is None:
        commit = "a" * 40
    return {"item": item, "risk": risk, "audited": audited, "commit": commit}


class TestFactoryItemValid:
    """A valid factory item proves the field is wired through to AvailableUpdate."""

    def test_one_valid_item(self):
        """One valid factory item should appear in the result."""
        item = _valid_item()
        data = _make_data(factory_items=[item])
        result = available_update(data)
        assert result is not None
        assert len(result.factory_items) == 1
        assert result.factory_items[0].model_dump() == item

    def test_two_valid_items(self):
        """Two valid factory items should both appear in the result."""
        items = [_valid_item("alpha"), _valid_item("beta", commit="b" * 40)]
        data = _make_data(factory_items=items)
        result = available_update(data)
        assert result is not None
        assert len(result.factory_items) == 2
        for idx, exp in enumerate(items):
            assert result.factory_items[idx].model_dump() == exp


class TestFactoryItemInvalidList:
    """Invalid items must reject the ENTIRE list, leaving factory_items empty."""

    def test_non_object_string(self):
        """A string in the list is not an object and should cause rejection."""
        data = _make_data(factory_items=["not-an-object"])
        result = available_update(data)
        assert result is not None
        assert result.factory_items == []
        assert result.desk_reasons == []

    def test_non_object_integer(self):
        """An integer in the list is not an object and should cause rejection."""
        data = _make_data(factory_items=[42])
        result = available_update(data)
        assert result is not None
        assert result.factory_items == []

    def test_non_object_null(self):
        """A null entry in the list is not an object and should cause rejection."""
        data = _make_data(factory_items=[None])
        result = available_update(data)
        assert result is not None
        assert result.factory_items == []

    def test_missing_item_field(self):
        """Missing the 'item' field makes the entry invalid."""
        data = _make_data(
            factory_items=[
                {
                    "risk": "R0",
                    "audited": True,
                    "commit": "b" * 40,
                }
            ]
        )
        result = available_update(data)
        assert result is not None
        assert result.factory_items == []

    def test_missing_risk_field(self):
        """Missing the 'risk' field makes the entry invalid."""
        data = _make_data(
            factory_items=[
                {
                    "item": "alpha",
                    "audited": True,
                    "commit": "b" * 40,
                }
            ]
        )
        result = available_update(data)
        assert result is not None
        assert result.factory_items == []

    def test_missing_audited_field(self):
        """Missing the 'audited' field makes the entry invalid."""
        data = _make_data(
            factory_items=[
                {
                    "item": "alpha",
                    "risk": "R0",
                    "commit": "b" * 40,
                }
            ]
        )
        result = available_update(data)
        assert result is not None
        assert result.factory_items == []

    def test_missing_commit_field(self):
        """Missing the 'commit' field makes the entry invalid."""
        data = _make_data(
            factory_items=[
                {
                    "item": "alpha",
                    "risk": "R0",
                    "audited": True,
                }
            ]
        )
        result = available_update(data)
        assert result is not None
        assert result.factory_items == []

    def test_unknown_field(self):
        """An unknown field should cause the entry to be rejected."""
        data = _make_data(
            factory_items=[
                {
                    "item": "alpha",
                    "risk": "R0",
                    "audited": True,
                    "commit": "b" * 40,
                    "extra": True,
                }
            ]
        )
        result = available_update(data)
        assert result is not None
        assert result.factory_items == []

    def test_short_commit(self):
        """A commit shorter than 40 hex characters is invalid."""
        data = _make_data(
            factory_items=[
                {
                    "item": "alpha",
                    "risk": "R0",
                    "audited": True,
                    "commit": "a" * 20,
                }
            ]
        )
        result = available_update(data)
        assert result is not None
        assert result.factory_items == []

    def test_uppercase_commit(self):
        """An uppercase commit is invalid; only lowercase hex is accepted."""
        data = _make_data(
            factory_items=[
                {
                    "item": "alpha",
                    "risk": "R0",
                    "audited": True,
                    "commit": "A" * 40,
                }
            ]
        )
        result = available_update(data)
        assert result is not None
        assert result.factory_items == []

    def test_unknown_risk(self):
        """A risk value outside R0/R1/R2 is invalid."""
        data = _make_data(
            factory_items=[
                {
                    "item": "alpha",
                    "risk": "R9",
                    "audited": True,
                    "commit": "b" * 40,
                }
            ]
        )
        result = available_update(data)
        assert result is not None
        assert result.factory_items == []

    def test_integer_audited(self):
        """Audited must be a bool, not an integer."""
        data = _make_data(
            factory_items=[
                {
                    "item": "alpha",
                    "risk": "R0",
                    "audited": 1,
                    "commit": "b" * 40,
                }
            ]
        )
        result = available_update(data)
        assert result is not None
        assert result.factory_items == []

    def test_string_audited(self):
        """Audited must be a bool, not a string."""
        data = _make_data(
            factory_items=[
                {
                    "item": "alpha",
                    "risk": "R0",
                    "audited": "true",
                    "commit": "b" * 40,
                }
            ]
        )
        result = available_update(data)
        assert result is not None
        assert result.factory_items == []

    def test_duplicate_item_different_commit(self):
        """Duplicate item name under a different commit is still a duplicate."""
        data = _make_data(
            factory_items=[
                _valid_item("alpha", commit="a" * 40),
                _valid_item("alpha", commit="b" * 40),
            ]
        )
        result = available_update(data)
        assert result is not None
        assert result.factory_items == []

    def test_duplicate_commit_different_id(self):
        """Duplicate commit with different item id is invalid."""
        data = _make_data(
            factory_items=[
                _valid_item("alpha", commit="a" * 40),
                _valid_item("beta", commit="a" * 40),
            ]
        )
        result = available_update(data)
        assert result is not None
        assert result.factory_items == []

    def test_good_first_bad_second(self):
        """A valid first item followed by a bad second item rejects the entire list."""
        data = _make_data(
            factory_items=[
                _valid_item("alpha"),
                {
                    "item": "beta",
                    "risk": "R0",
                    "audited": "yes",
                    "commit": "b" * 40,
                },
            ]
        )
        result = available_update(data)
        assert result is not None
        assert result.factory_items == []

    def test_desk_details_remain(self):
        """Even when factory_items are rejected, desk details remain available."""
        data = _make_data(factory_items=[42], desk_only=["rule"])
        result = available_update(data)
        assert result is not None
        assert result.factory_items == []
        assert result.desk_reasons == ["rule"]

    def test_legacy_report_without_field(self):
        """A legacy report without factory_items should produce identical desk details."""
        data_no_factory = _make_data(factory_items=None, desk_only=["rule"])
        result_no_factory = available_update(data_no_factory)

        data_with_empty = _make_data(factory_items=[], desk_only=["rule"])
        result_with_empty = available_update(data_with_empty)

        assert result_no_factory is not None
        assert result_with_empty is not None
        # Desk details should be identical
        assert result_no_factory.desk_reasons == result_with_empty.desk_reasons
        assert result_no_factory.desk_command == result_with_empty.desk_command
        assert result_no_factory.desk_account == result_with_empty.desk_account
        assert result_no_factory.desk_recovery == result_with_empty.desk_recovery
