"""Replay harness: score a candidate model on frozen past tasks (spec 8.6, 8.10).

Loads queue tasks from a past run directory, scores a candidate model's outputs against them,
and reports accepted share, review fixes and minutes. The harness also exposes the REVIEW-family
choice logic (prefer a different family from the coder; fall back to the local 27B) and the
router's deterministic local tier rule (resident vs swapped specialist by request size and kind).
This file is a protected path.
"""

from dataclasses import dataclass
from typing import Any, NoReturn

from aiplatform.inference.families import Family

REVIEW_FALLBACK_MODEL = "qwen3.6-27B-OptiQ-4bit"
"""The local 27B fallback reviewer (config/models.plan.json), never a 72B model."""

RESIDENT_THRESHOLD = 32_768
"""Request size in tokens above which a specialist is swapped in (8.10)."""


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


@dataclass(frozen=True)
class ReplayResult:
    """The score of a candidate model on a frozen suite.

    Attributes:
        accepted: Share of tasks that reached review and were merged without a review fix.
        review_fixes: Share of tasks that required a review fix.
        minutes: Total wall-clock minutes across all tasks.
    """

    accepted: float
    review_fixes: float
    minutes: float


def load_suite(suite_dir: str) -> list[dict[str, Any]]:
    """Load frozen past queue tasks from *suite_dir*.

    Reads each ``queue/work/<wi>/log.jsonl`` file, extracts the task metadata
    (id, family, request kind, request size in tokens, model used, verdict,
    review_fixes, minutes), and returns them as a list of dicts.

    Args:
        suite_dir: Path to the directory containing past queue work folders.

    Returns:
        A list of task dicts, each with keys: ``id``, ``family``, ``kind``,
        ``size_tokens``, ``model``, ``verdict``, ``review_fixes``, ``minutes``.
    """
    _ = suite_dir
    _not_written("rp1-load-suite")


def score(results: list[dict[str, Any]]) -> dict[str, float]:
    """Score a candidate model on frozen past tasks.

    Computes three metrics:
    - ``accepted``: share of tasks that reached review and were merged without
      a review fix (the queue records this as verdict == "approved" and
      review_fixes == 0).
    - ``review_fixes``: share of tasks that required at least one review fix.
    - ``minutes``: total wall-clock minutes across all tasks.

    Args:
        results: The list of task dicts from :func:`load_suite`.

    Returns:
        A dict with keys ``accepted``, ``review_fixes``, and ``minutes``.
    """
    _ = results
    _not_written("rp2-score")


def review_choice(coder_family: Family, catalog: dict[str, Any]) -> str:
    """The REVIEW-family model choice: prefer a different family from the coder.

    Looks up models in *catalog* whose ``family_of_origin`` differs from
    *coder_family*. Returns the first such model name. If none exists,
    falls back to :data:`REVIEW_FALLBACK_MODEL`.

    Args:
        coder_family: The coder's model family.
        catalog: The model catalog mapping model names to their metadata.

    Returns:
        The chosen model name.
    """
    _ = (coder_family, catalog)
    _not_written("rp3-review-choice")


def local_tier(
    kind: str,
    size_tokens: int,
    resident_model: str,
    specialists: dict[str, str],
) -> str:
    """The router's deterministic local tier rule.

    Compares like with like: *kind* against the resident model's family,
    and *size_tokens* against :data:`RESIDENT_THRESHOLD`.

    - If ``size_tokens`` is at or below the threshold, return the resident model.
    - Otherwise, look up the specialist for the family matching *kind*.
      If a specialist exists, return it; otherwise return the resident model.

    Args:
        kind: The request kind (e.g. "CODE", "REVIEW", "REASON").
        size_tokens: The request size in tokens.
        resident_model: The resident model name.
        specialists: A mapping from family name to specialist model name.

    Returns:
        The model name to use for this request.
    """
    _ = (kind, size_tokens, resident_model, specialists)
    _not_written("rp4-local-tier")
