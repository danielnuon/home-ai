"""Read the ten planner replay cases and check them."""

import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

import planner_cases

TOP = Path(__file__).resolve().parents[2]


def _make_case(overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return a valid replay case with optional field overrides."""
    case: dict[str, Any] = {
        "id": "replay-bills",
        "past": "fm1a-bill-candidates",
        "base": "87f411c4db552c96ba766dee56836a4c2bf850bf",
        "request": "When a bill could match more than one payment, show me all of them instead of picking one.",
        "reference_first_pass": True,
        "requirements": {
            "version": 1,
            "title": "List every payment that could settle a bill",
            "problem": [
                "A bill can fit several bank payments. Today a match is chosen, and the choice can be wrong without the Owner noticing.",
                "The Owner needs the full list of plausible payments for one bill, in a steady order, and no default.",
                "A bill has an owner (principal), an amount in cents and maybe a due date. A payment has an id, an owner, an amount in cents, a day, and whether it is already matched or linked.",
            ],
            "criteria": [
                {
                    "given": "a bill with an owner and a positive whole number of cents",
                    "when": "payments are compared with it",
                    "then": "every payment of the same owner with exactly the opposite amount is listed by id, unless it is already matched or linked",
                }
            ],
            "leaves_out": [],
        },
    }
    if overrides:
        case.update(overrides)
    return case


def _copy_real_file(tmp_path: Path) -> Path:
    """Copy the real planner_replays.json into tmp_path and return the path."""
    real = TOP / "config" / "factory" / "planner_replays.json"
    dst = tmp_path / "planner_replays.json"
    dst.write_text(real.read_text(encoding="utf-8"), encoding="utf-8")
    return dst


class TestLoadRealFile:
    """Test that the real file loads correctly."""

    def test_load_gives_10_cases(self) -> None:
        """Loading the real file returns exactly 10 cases."""
        cases = planner_cases.load(TOP)
        assert len(cases) == 10
        for case in cases:
            assert set(case.keys()) == {
                "id",
                "past",
                "base",
                "request",
                "reference_first_pass",
                "requirements",
            }
            assert isinstance(case["requirements"], dict)


class TestInvalidCases:
    """Parametrized tests for invalid case data, each expecting ValueError."""

    @pytest.mark.parametrize(
        "build_fn",
        [
            lambda tmp_path: _invalid_count(tmp_path, 9),
            lambda tmp_path: _invalid_count(tmp_path, 11),
            lambda tmp_path: _missing_key(tmp_path),
            lambda tmp_path: _extra_key(tmp_path),
            lambda tmp_path: _bad_id_prefix(tmp_path),
            lambda tmp_path: _bad_id_chars(tmp_path),
            lambda tmp_path: _repeated_id(tmp_path),
            lambda tmp_path: _repeated_past(tmp_path),
            lambda tmp_path: _short_base(tmp_path),
            lambda tmp_path: _uppercase_base(tmp_path),
            lambda tmp_path: _base_with_newline(tmp_path),
            lambda tmp_path: _blank_request(tmp_path),
            lambda tmp_path: _int_reference(tmp_path),
            lambda tmp_path: _requirements_no_criteria(tmp_path),
            lambda tmp_path: _version_2(tmp_path),
            lambda tmp_path: _cases_as_dict(tmp_path),
            lambda tmp_path: _spaces_request(tmp_path),
            lambda tmp_path: _number_case(tmp_path),
        ],
        ids=[
            "9 cases",
            "11 cases",
            "missing key",
            "extra key",
            "id atlas-1",
            "id replay-A",
            "repeated id",
            "repeated past",
            "base 39 chars",
            "uppercase base",
            "base with newline",
            "blank request",
            "reference_first_pass 1",
            "requirements without criteria",
            "version 2",
            "cases as dict",
            "request of spaces",
            "a number as case",
        ],
    )
    def test_invalid_cases_raise_value_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, build_fn: Any
    ) -> None:
        """Each invalid variation raises ValueError."""
        _copy_real_file(tmp_path)
        build_fn(tmp_path)
        monkeypatch.setattr(planner_cases, "FILE", "planner_replays.json")
        with pytest.raises(ValueError):
            planner_cases.load(tmp_path)


def _invalid_count(tmp_path: Path, count: int) -> None:
    """Write a file with exactly *count* cases."""
    real = TOP / "config" / "factory" / "planner_replays.json"
    data = json.loads(real.read_text(encoding="utf-8"))
    if count <= len(data["cases"]):
        data["cases"] = data["cases"][:count]
    else:
        data["cases"] = data["cases"] + [data["cases"][-1]]
    (tmp_path / "planner_replays.json").write_text(json.dumps(data), encoding="utf-8")


def _missing_key(tmp_path: Path) -> None:
    """Remove one key from the first case."""
    real = TOP / "config" / "factory" / "planner_replays.json"
    data = json.loads(real.read_text(encoding="utf-8"))
    del data["cases"][0]["base"]
    (tmp_path / "planner_replays.json").write_text(json.dumps(data), encoding="utf-8")


def _extra_key(tmp_path: Path) -> None:
    """Add an extra key to the first case."""
    real = TOP / "config" / "factory" / "planner_replays.json"
    data = json.loads(real.read_text(encoding="utf-8"))
    data["cases"][0]["extra"] = "nope"
    (tmp_path / "planner_replays.json").write_text(json.dumps(data), encoding="utf-8")


def _bad_id_prefix(tmp_path: Path) -> None:
    """Change the first id to 'atlas-1'."""
    real = TOP / "config" / "factory" / "planner_replays.json"
    data = json.loads(real.read_text(encoding="utf-8"))
    data["cases"][0]["id"] = "atlas-1"
    (tmp_path / "planner_replays.json").write_text(json.dumps(data), encoding="utf-8")


def _bad_id_chars(tmp_path: Path) -> None:
    """Change the first id to 'replay-A'."""
    real = TOP / "config" / "factory" / "planner_replays.json"
    data = json.loads(real.read_text(encoding="utf-8"))
    data["cases"][0]["id"] = "replay-A"
    (tmp_path / "planner_replays.json").write_text(json.dumps(data), encoding="utf-8")


def _repeated_id(tmp_path: Path) -> None:
    """Duplicate the first id on the second case."""
    real = TOP / "config" / "factory" / "planner_replays.json"
    data = json.loads(real.read_text(encoding="utf-8"))
    data["cases"][1]["id"] = data["cases"][0]["id"]
    (tmp_path / "planner_replays.json").write_text(json.dumps(data), encoding="utf-8")


def _repeated_past(tmp_path: Path) -> None:
    """Duplicate the first past on the second case."""
    real = TOP / "config" / "factory" / "planner_replays.json"
    data = json.loads(real.read_text(encoding="utf-8"))
    data["cases"][1]["past"] = data["cases"][0]["past"]
    (tmp_path / "planner_replays.json").write_text(json.dumps(data), encoding="utf-8")


def _short_base(tmp_path: Path) -> None:
    """Make the first base 39 characters long."""
    real = TOP / "config" / "factory" / "planner_replays.json"
    data = json.loads(real.read_text(encoding="utf-8"))
    data["cases"][0]["base"] = data["cases"][0]["base"][:-1]
    (tmp_path / "planner_replays.json").write_text(json.dumps(data), encoding="utf-8")


def _uppercase_base(tmp_path: Path) -> None:
    """Make the first base contain uppercase hex."""
    real = TOP / "config" / "factory" / "planner_replays.json"
    data = json.loads(real.read_text(encoding="utf-8"))
    base = data["cases"][0]["base"]
    data["cases"][0]["base"] = base[:10] + "A" + base[11:]
    (tmp_path / "planner_replays.json").write_text(json.dumps(data), encoding="utf-8")


def _base_with_newline(tmp_path: Path) -> None:
    """Append a newline to the first base."""
    real = TOP / "config" / "factory" / "planner_replays.json"
    data = json.loads(real.read_text(encoding="utf-8"))
    data["cases"][0]["base"] = data["cases"][0]["base"] + "\n"
    (tmp_path / "planner_replays.json").write_text(json.dumps(data), encoding="utf-8")


def _blank_request(tmp_path: Path) -> None:
    """Make the first request blank."""
    real = TOP / "config" / "factory" / "planner_replays.json"
    data = json.loads(real.read_text(encoding="utf-8"))
    data["cases"][0]["request"] = ""
    (tmp_path / "planner_replays.json").write_text(json.dumps(data), encoding="utf-8")


def _spaces_request(tmp_path: Path) -> None:
    """Make the first request only spaces."""
    real = TOP / "config" / "factory" / "planner_replays.json"
    data = json.loads(real.read_text(encoding="utf-8"))
    data["cases"][0]["request"] = "  "
    (tmp_path / "planner_replays.json").write_text(json.dumps(data), encoding="utf-8")


def _number_case(tmp_path: Path) -> None:
    """Make the first case a number."""
    real = TOP / "config" / "factory" / "planner_replays.json"
    data = json.loads(real.read_text(encoding="utf-8"))
    data["cases"][0] = 5
    (tmp_path / "planner_replays.json").write_text(json.dumps(data), encoding="utf-8")


def _int_reference(tmp_path: Path) -> None:
    """Make reference_first_pass the int 1 instead of bool True."""
    real = TOP / "config" / "factory" / "planner_replays.json"
    data = json.loads(real.read_text(encoding="utf-8"))
    data["cases"][0]["reference_first_pass"] = 1
    (tmp_path / "planner_replays.json").write_text(json.dumps(data), encoding="utf-8")


def _requirements_no_criteria(tmp_path: Path) -> None:
    """Remove criteria from the first case's requirements."""
    real = TOP / "config" / "factory" / "planner_replays.json"
    data = json.loads(real.read_text(encoding="utf-8"))
    del data["cases"][0]["requirements"]["criteria"]
    (tmp_path / "planner_replays.json").write_text(json.dumps(data), encoding="utf-8")


def _version_2(tmp_path: Path) -> None:
    """Change the top-level version to 2."""
    real = TOP / "config" / "factory" / "planner_replays.json"
    data = json.loads(real.read_text(encoding="utf-8"))
    data["version"] = 2
    (tmp_path / "planner_replays.json").write_text(json.dumps(data), encoding="utf-8")


def _cases_as_dict(tmp_path: Path) -> None:
    """Make cases a dict instead of a list."""
    real = TOP / "config" / "factory" / "planner_replays.json"
    data = json.loads(real.read_text(encoding="utf-8"))
    data["cases"] = {i: c for i, c in enumerate(data["cases"])}
    (tmp_path / "planner_replays.json").write_text(json.dumps(data), encoding="utf-8")
