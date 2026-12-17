"""The settings store (spec 7.9, 23.2): every operating choice, its history, and one-step revert.

The rule (spec 7.4, 7.16 rule 3): tightening (less exposure, spend or automation) never needs a
step-up; loosening always does; a value past a hard limit is refused whatever proof comes with
it. Brain's mock gate applies the same rule (`control_center.backends.mock.setting_rules`), and
`tests/aiplatform/test_approval_gate_settings.py` runs the same cases through both.

What each setting may hold comes from `config/settings.defaults.yaml` (spec 22.13), installed
root-owned at the desk; the store keeps only current values and history.
"""

import json
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

Direction = Literal["tighten", "loosen", "neutral"]
Via = Literal["discord", "control_center", "desk"]
Kind = Literal["switch", "level", "choice", "money"]


class SettingError(Exception):
    """A change was refused; the message is safe to show the Owner."""


@dataclass(frozen=True)
class SettingSpec:
    """What a setting may hold, from `settings.defaults.yaml`."""

    key: str
    kind: Kind
    default: str
    choices: tuple[str, ...] = ()
    on_is_loosening: bool = True
    """For a switch: whether turning it on loosens (most) or turning it off does."""
    ceiling: int | None = None
    """For money: the `policy.yaml` ceiling in whole dollars a month."""


POLICY_SPEND_KEYS = {
    "budget.anthropic": "cloud",
    "budget.openai": "cloud",
    "budget.video": "video",
    "budget.voice": "voice",
    "budget.offsite": "offsite_storage",
}
"""Which `spend_ceiling_usd_monthly` entry in `policy.yaml` caps each money setting."""


@dataclass(frozen=True)
class HardLimits:
    """The `policy.yaml` ceilings the store enforces (spec 22.2), set at the desk.

    A spec's own ceiling is used when it is lower.
    """

    spend_ceiling_usd_monthly: int | None = None
    """The global cap, which no single setting may pass."""
    spend_ceilings: dict[str, int] = field(default_factory=dict)
    """Per setting key, from the category in `POLICY_SPEND_KEYS`."""

    @classmethod
    def from_policy(cls, raw: dict[str, object]) -> "HardLimits":
        """Read the ceilings from a loaded `policy.yaml` (Phase 3's `Policy.raw`).

        Args:
            raw: Every section of the policy, as loaded.

        Returns:
            The limits.
        """
        spend = raw.get("spend_ceiling_usd_monthly")
        caps = {str(k): int(v) for k, v in spend.items()} if isinstance(spend, dict) else {}
        per_key = {key: caps[cat] for key, cat in POLICY_SPEND_KEYS.items() if cat in caps}
        return cls(spend_ceiling_usd_monthly=caps.get("global"), spend_ceilings=per_key)


@dataclass(frozen=True)
class Change:
    """One row of a setting's history."""

    id: int
    key: str
    old: str
    new: str
    direction: Direction
    proof: str
    via: Via
    time: float
    reverted_by: int | None


@dataclass
class ChangeRequest:
    """A requested change and who asks for it."""

    key: str
    value: str
    via: Via
    actor: str
    proof_kinds: list[str] = field(default_factory=list)
    """Filled in by the gate after it consumed a proof: what proved the Owner present."""


def load_specs(path: Path) -> dict[str, SettingSpec]:
    """Read `settings.defaults.yaml` (JSON syntax, which is YAML too, as `models.lock` does)."""
    data = json.loads(path.read_text())
    specs = {}
    for entry in data["settings"]:
        entry["choices"] = tuple(entry.get("choices", ()))
        spec = SettingSpec(**entry)
        specs[spec.key] = spec
    return specs


def validate(spec: SettingSpec, value: str, limits: HardLimits) -> None:
    """Refuse a value the setting cannot take, or one past a hard limit.

    Args:
        spec: The setting's spec.
        value: The new value.
        limits: The `policy.yaml` ceilings.

    Raises:
        SettingError: Not a valid value, or above the ceiling.
    """
    if spec.kind == "switch" and value not in ("on", "off"):
        raise SettingError(f"{spec.key} is a switch: use on or off.")
    if spec.kind in ("level", "choice") and value not in spec.choices:
        raise SettingError(f"{value} is not one of the choices for {spec.key}.")
    if spec.kind == "money":
        if not (value.isascii() and value.isdigit()):
            raise SettingError("A cap is a whole number of dollars.")
        caps = (spec.ceiling, limits.spend_ceiling_usd_monthly, limits.spend_ceilings.get(spec.key))
        ceilings = [c for c in caps if c is not None]
        if ceilings and int(value) > min(ceilings):
            raise SettingError(
                f"${value} is above the hard limit of ${min(ceilings)} a month, which only "
                "changes at the desk."
            )


def direction(spec: SettingSpec, current: str, value: str) -> Direction:
    """Whether moving from `current` to `value` tightens, loosens, or is a free choice."""
    if current == value:
        return "neutral"
    if spec.kind == "switch":
        loosening = (value == "on") == spec.on_is_loosening
        return "loosen" if loosening else "tighten"
    if spec.kind == "level":
        return "loosen" if spec.choices.index(value) > spec.choices.index(current) else "tighten"
    if spec.kind == "money":
        return "loosen" if int(value) > int(current) else "tighten"
    return "neutral"


class SettingsStore:
    """Current values and history in `gate.db`. The caller serializes access and checks proofs."""

    def __init__(
        self,
        db: sqlite3.Connection,
        specs: dict[str, SettingSpec],
        limits: HardLimits,
        clock: Callable[[], float],
    ) -> None:
        """Seed any setting the store has never held with its default.

        A value still as seeded (nobody has changed it) follows its default when a release
        tightens that default, so an install fails closed without the Owner's help; a looser
        new default never moves a stored value, and a value the Owner set is never touched.
        """
        self._db = db
        self.specs = specs
        self.limits = limits
        self._clock = clock
        now = clock()
        for spec in specs.values():
            db.execute(
                "INSERT OR IGNORE INTO settings VALUES (?, ?, 'defaults', 'defaults', ?)",
                (spec.key, json.dumps(spec.default), now),
            )
            row = db.execute(
                "SELECT value_json FROM settings WHERE key = ? AND updated_via = 'defaults'",
                (spec.key,),
            ).fetchone()
            if row is not None and direction(spec, json.loads(row[0]), spec.default) == "tighten":
                db.execute(
                    "UPDATE settings SET value_json = ?, updated_at = ? WHERE key = ?",
                    (json.dumps(spec.default), now, spec.key),
                )

    def spec(self, key: str) -> SettingSpec:
        """The setting's spec.

        Args:
            key: The setting.

        Returns:
            The setting's spec.

        Raises:
            SettingError: No such setting.
        """
        try:
            return self.specs[key]
        except KeyError:
            raise SettingError(f"There is no setting called {key}.") from None

    def values(self) -> dict[str, str]:
        """Every setting's current value."""
        rows = self._db.execute("SELECT key, value_json FROM settings").fetchall()
        return {r["key"]: json.loads(r["value_json"]) for r in rows if r["key"] in self.specs}

    def value(self, key: str) -> str:
        """One setting's current value."""
        self.spec(key)
        row = self._db.execute("SELECT value_json FROM settings WHERE key = ?", (key,)).fetchone()
        return str(json.loads(row["value_json"]))

    def plan(self, key: str, value: str) -> Direction:
        """Validate a change and say which way it goes, without applying it.

        Args:
            key: The setting.
            value: The new value.

        Returns:
            Which way the change goes.

        Raises:
            SettingError: Unknown setting, invalid value, or past a hard limit.
        """  # noqa: DOC502 raised by spec() and validate()
        spec = self.spec(key)
        validate(spec, value, self.limits)
        return direction(spec, self.value(key), value)

    def apply(self, request: ChangeRequest, proof: str, reverts: int | None = None) -> Change:
        """Write a change that the gate has already planned and, if needed, proved.

        Args:
            request: The change.
            proof: What proved it: none, totp, passkey or desk.
            reverts: The history row this change reverts, if it is a revert.

        Returns:
            The new history row.
        """
        old = self.value(request.key)
        moved = direction(self.spec(request.key), old, request.value)
        now = self._clock()
        self._db.execute(
            "UPDATE settings SET value_json = ?, updated_by = ?, updated_via = ?, updated_at = ? "
            "WHERE key = ?",
            (json.dumps(request.value), request.actor, request.via, now, request.key),
        )
        cursor = self._db.execute(
            "INSERT INTO settings_history (key, old_value_json, new_value_json, direction, proof, "
            "via, time) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                request.key,
                json.dumps(old),
                json.dumps(request.value),
                moved,
                proof,
                request.via,
                now,
            ),
        )
        change_id = int(cursor.lastrowid or 0)
        if reverts is not None:
            self._db.execute(
                "UPDATE settings_history SET reverted_by = ? WHERE id = ?", (change_id, reverts)
            )
        return Change(
            change_id, request.key, old, request.value, moved, proof, request.via, now, None
        )

    def history(self, key: str) -> list[Change]:
        """A setting's changes, newest first."""
        rows = self._db.execute(
            "SELECT * FROM settings_history WHERE key = ? ORDER BY id DESC", (key,)
        ).fetchall()
        return [
            Change(
                r["id"],
                r["key"],
                json.loads(r["old_value_json"]),
                json.loads(r["new_value_json"]),
                r["direction"],
                r["proof"],
                r["via"],
                r["time"],
                r["reverted_by"],
            )
            for r in rows
        ]

    def latest_unreverted(self, key: str) -> Change:
        """The change a revert undoes: the newest one not already reverted.

        Args:
            key: The setting.

        Returns:
            The change to undo.

        Raises:
            SettingError: The setting has never changed, or every change is reverted.
        """
        for change in self.history(key):
            if change.reverted_by is None and not self._is_revert(change.id):
                return change
        raise SettingError(f"{key} has no earlier value.")

    def _is_revert(self, change_id: int) -> bool:
        row = self._db.execute(
            "SELECT 1 FROM settings_history WHERE reverted_by = ?", (change_id,)
        ).fetchone()
        return row is not None
