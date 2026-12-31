"""Tests for FactoryItem and AvailableUpdate factory_items field."""

import pytest
from pydantic import ValidationError

from control_center.contract.release import AvailableUpdate, FactoryItem


def test_factory_item_model_dump() -> None:
    """FactoryItem serialises with all four fields."""
    item = FactoryItem(
        item="alpha-1",
        risk="R1",
        audited=True,
        commit="a" * 40,
    )
    dump = item.model_dump()
    assert dump == {
        "item": "alpha-1",
        "risk": "R1",
        "audited": True,
        "commit": "a" * 40,
    }


def test_factory_item_missing_fields() -> None:
    """FactoryItem raises ValidationError when any required field is absent."""
    with pytest.raises(ValidationError):
        FactoryItem()
    with pytest.raises(ValidationError):
        FactoryItem(item="alpha-1")
    with pytest.raises(ValidationError):
        FactoryItem(item="alpha-1", risk="R1")
    with pytest.raises(ValidationError):
        FactoryItem(item="alpha-1", risk="R1", audited=True)


def test_factory_item_valid_ids() -> None:
    """Valid item ids pass validation."""
    for valid_id in ["a", "a-b", "a1-b2", "alpha-1", "z-9"]:
        FactoryItem(item=valid_id, risk="R0", audited=False, commit="b" * 40)


def test_factory_item_overlong_ids() -> None:
    """Item ids longer than 64 characters are rejected."""
    with pytest.raises(ValidationError):
        FactoryItem(item="a" * 65, risk="R0", audited=False, commit="b" * 40)


def test_factory_item_short_hashes() -> None:
    """Commit hashes shorter than 40 hex characters are rejected."""
    with pytest.raises(ValidationError):
        FactoryItem(item="a", risk="R0", audited=False, commit="a" * 39)


def test_factory_item_invalid_risk() -> None:
    """Risk values outside R0/R1/R2 are rejected."""
    with pytest.raises(ValidationError):
        FactoryItem(item="a", risk="R3", audited=False, commit="b" * 40)
    with pytest.raises(ValidationError):
        FactoryItem(item="a", risk="r0", audited=False, commit="b" * 40)


def test_factory_item_string_audit_flag() -> None:
    """Audited rejects string values because strict=True."""
    with pytest.raises(ValidationError):
        FactoryItem(item="a", risk="R0", audited="true", commit="b" * 40)
    with pytest.raises(ValidationError):
        FactoryItem(item="a", risk="R0", audited="false", commit="b" * 40)


def test_factory_item_integer_audit_flag() -> None:
    """Audited rejects integer values because strict=True."""
    with pytest.raises(ValidationError):
        FactoryItem(item="a", risk="R0", audited=1, commit="b" * 40)
    with pytest.raises(ValidationError):
        FactoryItem(item="a", risk="R0", audited=0, commit="b" * 40)


def test_available_update_independent_default_lists() -> None:
    """Two minimally populated AvailableUpdates have independent factory_items lists."""
    update1 = AvailableUpdate(
        commit="a" * 40,
        short="aaaaa",
        behind=1,
        changes=[],
        files=0,
        services=[],
        needs_desk=False,
        desk_reasons=[],
        desk_command="",
        desk_account="",
        desk_recovery="",
    )
    update2 = AvailableUpdate(
        commit="b" * 40,
        short="bbbbb",
        behind=1,
        changes=[],
        files=0,
        services=[],
        needs_desk=False,
        desk_reasons=[],
        desk_command="",
        desk_account="",
        desk_recovery="",
    )
    update1.factory_items.append(FactoryItem(item="x-1", risk="R0", audited=True, commit="c" * 40))
    assert len(update1.factory_items) == 1
    assert len(update2.factory_items) == 0


def test_factory_item_json_roundtrip() -> None:
    """FactoryItem roundtrips through JSON without loss."""
    item = FactoryItem(
        item="alpha-1",
        risk="R1",
        audited=True,
        commit="a" * 40,
    )
    json_str = item.model_dump_json()
    restored = FactoryItem.model_validate_json(json_str)
    assert restored.item == item.item
    assert restored.risk == item.risk
    assert restored.audited == item.audited
    assert restored.commit == item.commit


@pytest.mark.parametrize("risk", ["R0", "R1", "R2"])
def test_factory_item_risk_roundtrip(risk: str) -> None:
    """Each valid risk level round-trips through FactoryItem, model_dump and model_validate."""
    item = FactoryItem(
        item="round-1",
        risk=risk,
        audited=False,
        commit="c" * 40,
    )
    dump = item.model_dump(mode="json")
    assert dump["risk"] == risk
    restored = FactoryItem.model_validate(dump)
    assert restored.risk == risk


def test_factory_item_empty_risk_rejected() -> None:
    """An empty string for risk raises ValidationError."""
    with pytest.raises(ValidationError):
        FactoryItem(item="a", risk="", audited=False, commit="b" * 40)


def test_factory_item_r3_rejected() -> None:
    """R3 is not a valid risk and raises ValidationError."""
    with pytest.raises(ValidationError):
        FactoryItem(item="a", risk="R3", audited=False, commit="b" * 40)


def test_factory_item_risk_json_schema_enumeration() -> None:
    """The JSON schema for risk enumerates exactly R0, R1, R2 in order."""
    schema = FactoryItem.model_json_schema()
    risk_schema = schema["properties"]["risk"]
    assert risk_schema["enum"] == ["R0", "R1", "R2"]
