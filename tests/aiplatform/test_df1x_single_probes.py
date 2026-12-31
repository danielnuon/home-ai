"""Reviewer tests run one by one, and a failed one is named for the task that has to fix it."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq
from verdict import Probe

from tests.aiplatform import test_lr6a_review_run as ex


def reviewed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, names: list[str], bad: set[str]
) -> dict[str, object]:
    """The stored review when the tests in ``bad`` fail."""
    q = tq.Queue(tmp_path / "q")
    review = ex._review(q)
    good = {"state": "review", "sha": ex.SHA, "work_item": "request-a"}
    q.save(tq.new_task("a", {"data_class": "public"}, None) | good, "review")
    probes = [{"name": name, "code": f"def {name}():\n    pass"} for name in names]
    ex._agent(monkeypatch, tmp_path, ex.patch(ex._verdict_text("approve", [], probes)))

    def run(_sha: str, probes: tuple[Probe, ...]) -> bool:
        (probe,) = probes
        return probe.name not in bad

    monkeypatch.setattr(tq, "_run_review_probes", run)
    return tq.review_attempt(review, q, tmp_path / "log", {})["local_review"]


def test_only_the_failed_test_is_named(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """A later test that passes doesn't hide an earlier one that failed."""
    local = reviewed(monkeypatch, tmp_path, ["test_a", "test_b", "test_c"], {"test_b"})
    assert local["probe_result"] == {"sha": ex.SHA, "count": 3, "passed": False}
    assert (local["verdict"], local["blocks"]) == ("changes", True)
    why = "Review tests that did not pass on this commit: test_b"
    assert [finding["why"] for finding in local["findings"]] == [why]


def test_many_failed_tests_stay_one_short_line(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Five names at most, and how many more there are."""
    names = [f"test_{letter}" for letter in "abcdefg"]
    local = reviewed(monkeypatch, tmp_path, names, set(names))
    assert local["findings"][-1]["why"].endswith(
        "test_a, test_b, test_c, test_d, test_e and 2 more"
    )


@pytest.mark.parametrize(
    "pair",
    [
        ("from __future__ import annotations\n", "from __future__ import annotations\n"),
        ("import datetime\n", "from datetime import datetime\n"),
    ],
)
def test_each_test_gets_a_file_of_its_own(pair: tuple[str, str]) -> None:
    """The source of one test never holds the other's imports, and compiles alone."""
    for number, head in enumerate(pair):
        name = f"test_{number}"
        probe = Probe(name, f"{head}\ndef {name}():\n    assert True")
        compile(tq.probe_gate.module_text((probe,)), name, "exec")
