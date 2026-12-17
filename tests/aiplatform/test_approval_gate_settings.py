"""The settings store (spec 7.9, 23.2) and its parity with Brain's mock rules."""

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest

from aiplatform.approval_gate.gate import GateError
from aiplatform.approval_gate.settings import (
    HardLimits,
    SettingError,
    SettingSpec,
    SettingsStore,
    direction,
    load_specs,
    validate,
)
from aiplatform.approval_gate.store import open_db
from aiplatform.policy import load_policy
from control_center.backends.errors import RefusedError
from control_center.backends.mock import setting_rules
from control_center.backends.mock.fixtures import settings as fixtures
from control_center.contract.gate import Setting
from tests.aiplatform.gate_fixtures import BRAIN, SPECS, World, build_world


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    """A gate with the Owner's phone enrolled."""
    world = build_world(tmp_path)
    world.enroll_first_passkey()
    yield world


def test_tightening_takes_one_tap_and_loosening_needs_a_step_up(world: World) -> None:
    """Exit criterion: loosening a setting needs a step-up (in Brain, a passkey)."""
    gate = world.gate
    with pytest.raises(GateError, match="step-up"):
        gate.change_setting("cloud.providers.anthropic", "on", BRAIN)
    assert gate.settings.value("cloud.providers.anthropic") == "off"
    gate.change_setting("cloud.providers.anthropic", "on", world.brain())
    result = gate.change_setting("cloud.providers.anthropic", "off", BRAIN)
    assert result["direction"] == "tighten"


def test_hard_limit_is_refused_whatever_the_proof(world: World) -> None:
    """A value past the `policy.yaml` ceiling is refused even with a passkey."""
    with pytest.raises(GateError, match="hard limit"):
        world.gate.change_setting("budget.anthropic", "100000", world.brain())


def test_policy_ceiling_lower_than_the_spec_wins() -> None:
    """The lower of the setting's ceiling and `policy.yaml`'s spend ceiling applies."""
    spec = next(s for s in world_specs() if s.kind == "money")
    with pytest.raises(SettingError):
        validate(spec, "10", HardLimits(spend_ceiling_usd_monthly=5))


def world_specs() -> list[SettingSpec]:
    """The gate's specs from the defaults file."""
    return list(load_specs(SPECS).values())


def test_history_and_revert(world: World) -> None:
    """Every change is in the history; revert goes back one step, with a step-up if loosening."""
    gate = world.gate
    gate.change_setting("budget.anthropic", "20", world.brain())
    gate.change_setting("budget.anthropic", "5", BRAIN)
    history = gate.settings.history("budget.anthropic")
    assert [(c.old, c.new, c.direction) for c in history] == [
        ("20", "5", "tighten"),
        ("0", "20", "loosen"),
    ]
    assert history[1].proof == "passkey"
    with pytest.raises(GateError, match="step-up"):
        gate.revert_setting("budget.anthropic", BRAIN)
    gate.revert_setting("budget.anthropic", world.brain())
    assert gate.settings.value("budget.anthropic") == "20"
    gate.revert_setting("budget.anthropic", BRAIN)
    assert gate.settings.value("budget.anthropic") == "0"
    with pytest.raises(GateError, match="no earlier value"):
        gate.revert_setting("budget.anthropic", BRAIN)


def test_unknown_setting_and_bad_value_are_refused(world: World) -> None:
    """Only settings in `settings.defaults.yaml`, and only their values."""
    with pytest.raises(GateError, match="no setting"):
        world.gate.change_setting("not.a.setting", "on", BRAIN)
    with pytest.raises(GateError, match="switch"):
        world.gate.change_setting("cloud.providers.anthropic", "maybe", BRAIN)


def candidate_values(setting: Setting) -> list[str]:
    """Values worth trying on a setting: every choice, or amounts around its ceiling."""
    if setting.kind == "money":
        top = setting.ceiling or 50
        return ["0", "1", str(top), str(top + 1)]
    return setting.choices or (["on", "off"] if setting.kind == "switch" else [])


def mock_valid(setting: Setting, value: str) -> bool:
    """Whether Brain's mock rule accepts the value."""
    try:
        setting_rules.validate(setting, value)
    except RefusedError:
        return False
    return True


def test_gate_and_mock_agree_on_every_setting_and_value() -> None:
    """The real rule and Brain's mock rule classify every fixture change the same way."""
    specs = {s.key: s for s in world_specs()}
    cases = [
        (setting, value)
        for setting in fixtures.settings(datetime(2026, 1, 1, tzinfo=UTC))
        for value in candidate_values(setting)
    ]
    for setting, value in cases:
        spec = specs[setting.key]
        if not mock_valid(setting, value):
            with pytest.raises(SettingError):
                validate(spec, value, HardLimits())
            continue
        gate_loosens = direction(spec, setting.value, value) == "loosen"
        assert gate_loosens == setting_rules.is_loosening(setting, value), (setting.key, value)


def test_policy_ceilings_cap_each_budget() -> None:
    """The template `policy.yaml` caps each budget by its category and the global cap."""
    limits = HardLimits.from_policy(load_policy(Path("config/policy.yaml")).raw)
    assert limits.spend_ceilings["budget.voice"] == 20
    assert limits.spend_ceiling_usd_monthly == 190
    voice = SettingSpec(key="budget.voice", kind="money", default="0")
    validate(voice, "20", limits)
    with pytest.raises(SettingError):
        validate(voice, "21", limits)


def test_a_tightened_default_reaches_only_untouched_values(tmp_path: Path) -> None:
    """A new stricter default moves a value still as seeded; never the Owner's, never looser."""

    def specs(stepup: str, voice: str) -> dict[str, SettingSpec]:
        return {
            "stepup.restricted_views": SettingSpec(
                "stepup.restricted_views", "switch", stepup, on_is_loosening=False
            ),
            "voice.enabled": SettingSpec("voice.enabled", "switch", voice),
        }

    db = open_db(tmp_path / "gate.db")
    old = SettingsStore(db, specs("off", "off"), HardLimits(), lambda: 1.0)
    assert old.value("stepup.restricted_views") == "off"
    store = SettingsStore(db, specs("on", "on"), HardLimits(), lambda: 2.0)
    assert store.value("stepup.restricted_views") == "on"  # stricter default: followed
    assert store.value("voice.enabled") == "off"  # looser default: not followed
    db.execute(
        "UPDATE settings SET value_json = '\"off\"', updated_via = 'control_center' "
        "WHERE key = 'stepup.restricted_views'"
    )
    store = SettingsStore(db, specs("on", "on"), HardLimits(), lambda: 3.0)
    assert store.value("stepup.restricted_views") == "off"  # the Owner's choice stands
