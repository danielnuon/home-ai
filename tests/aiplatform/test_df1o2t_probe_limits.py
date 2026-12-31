"""Which reviewer tests the queue accepts before anything runs in the sandbox."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import probe_gate
import verdict
from verdict import Probe


def plain(number: int) -> Probe:
    """One acceptable test."""
    return Probe(f"test_{number}", f"def test_{number}():\n    assert True")


def one(code: str, name: str = "test_one") -> tuple[Probe, ...]:
    """A single probe with this source."""
    return (Probe(name, code),)


REFUSED = {
    "empty": (),
    "list": [plain(1)],
    "duplicate name": (plain(1), plain(1)),
    "eleven": tuple(plain(n) for n in range(verdict.MAX_PROBES + 1)),
    "bad name": one("def bad():\n    pass", "bad"),
    "other name": one("def test_two():\n    pass"),
    "fixture": one("def test_one(tmp_path):\n    pass"),
    "default": one("def test_one(a=1):\n    pass"),
    "keyword only": one("def test_one(*, a):\n    pass"),
    "star args": one("def test_one(*args):\n    pass"),
    "return type": one("def test_one() -> None:\n    pass"),
    "decorator": one("@print\ndef test_one():\n    pass"),
    "async": one("async def test_one():\n    pass"),
    "statement before": one("A = 1\ndef test_one():\n    pass"),
    "statement after": one("def test_one():\n    pass\nA = 1"),
    "syntax error": one("def test_one(:\n    pass"),
    "no code": one(""),
    "too long": one("def test_one():\n    pass\n#" + "x" * verdict.MAX_PROBE_CODE),
}


@pytest.mark.parametrize("probes", REFUSED.values(), ids=REFUSED.keys())
def test_bad_probes_are_refused(probes: tuple[Probe, ...]) -> None:
    """Each fault alone refuses the whole set."""
    with pytest.raises(ValueError):
        probe_gate.module_text(probes)


def test_ten_plain_tests_are_accepted() -> None:
    """The limit itself passes, and an import may stand before a test."""
    first = Probe("test_imports", "import json\n\ndef test_imports():\n    assert json")
    probes = (first, *(plain(n) for n in range(verdict.MAX_PROBES - 1)))
    assert probe_gate.module_text(probes) == verdict.probe_module(probes)


def test_longest_code_is_accepted() -> None:
    """Code of exactly the largest size passes."""
    code = "def test_one():\n    pass\n#"
    probes = one(code + "x" * (verdict.MAX_PROBE_CODE - len(code)))
    assert probe_gate.module_text(probes) == verdict.probe_module(probes)
