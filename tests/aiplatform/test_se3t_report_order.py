"""The known-bug report lists the model with the newest result first (se3)."""

import sys
from pathlib import Path
from typing import Any

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))
import seeded_review  # noqa: E402


def result(model: str, day: str) -> dict[str, Any]:
    """One caught bug."""
    return {"day": day, "seed": "a", "model": model, "verdict": "changes", "caught": True}


def test_the_newest_model_first_then_by_name() -> None:
    """The names sort the other way round, so sorting by name alone fails."""
    rows = [
        result("a-old", "2026-01-01"),
        result("z-new", "2026-01-02"),
        result("m-new", "2026-01-02"),
    ]
    lines = seeded_review.report(rows, []).split("\n")
    names = [line for line in lines if line.startswith("## ")]
    assert names == ["## m-new", "## z-new", "## a-old"]
