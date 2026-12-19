"""Post-install validator: checks that merged items built correctly (spec v2 9.3.2).

After an install the validator compares the installed commit with ``origin/main``,
fetches Brain's page-state list from ``GET http://127.0.0.1:8406/api/build``, and
checks every page a merged item touched is not ``not_built``. It writes
``queue/validation.json`` with the results and, on failure, a heal evidence file
(see pl-heal).

Queue tasks vl1-vl4 write the bodies; the docstrings and constants are the contract
(pinned in ``test_factory_contracts.py``). This file is itself a protected path.
"""

from typing import Any, NoReturn

import httpx


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


COMMIT_PATH = "/opt/aiplatform/current/COMMIT"
"""Path to the installed commit file."""

BRAIN_API = "http://127.0.0.1:8406/api/build"
"""Brain's build page-state API endpoint."""

VALIDATION_PATH = "queue/validation.json"
"""Where the validator writes its results."""

HEAL_EVIDENCE_PREFIX = "queue/heal-evidence-"
"""Prefix for heal evidence files written on failure."""


def read_installed_commit() -> str:
    """Read the installed commit from ``COMMIT_PATH``.

    Returns the commit sha as a stripped string.

    Returns:
        The installed commit sha.

    Raises:
        FileNotFoundError: When ``COMMIT_PATH`` does not exist.
    """
    _not_written("vl1-read-commit")


def fetch_page_states(session: httpx.Client) -> list[dict[str, Any]]:
    """Fetch Brain's page-state list from the build API.

    Calls ``GET http://127.0.0.1:8406/api/build`` and returns the JSON list.
    Each item has keys ``id``, ``state``, and ``pages`` (list of page dicts
    with ``path`` and ``state``).

    Args:
        session: A :class:`requests.Session` for the HTTP call.

    Returns:
        The list of page-state dicts from the API.
    """
    _not_written("vl2-fetch-states")


def load_merged_items(path: str) -> list[dict[str, Any]]:
    """Load the integrator ledger and return merged items with their touched pages.

    Reads the ledger JSON at ``path`` (the integrator's ledger file). Each merged
    item dict has ``id``, ``pages`` (list of touched file paths), and ``risk``.

    Args:
        path: The ledger file path.

    Returns:
        The list of merged item dicts.
    """
    _not_written("vl3-load-items")


def check_pages(
    page_states: list[dict[str, Any]],
    merged_items: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Check every page a merged item touched is not ``not_built``.

    For each merged item, looks up every page in ``page_states`` by path and
    verifies the page state is not ``"not_built"``. Returns a list of failure
    dicts with keys ``item_id``, ``page``, and ``state``.

    Args:
        page_states: The page-state list from Brain.
        merged_items: The merged items with their touched pages.

    Returns:
        A list of failure dicts for pages that are ``not_built``.
    """
    _not_written("vl4-check-pages")


def write_validation(
    failures: list[dict[str, Any]],
    installed_commit: str,
    origin_commit: str,
) -> None:
    """Write ``queue/validation.json`` with the validation results.

    The JSON has keys ``installed_commit``, ``origin_commit``, ``failures``,
    and ``ok`` (True when ``failures`` is empty).

    Args:
        failures: The list of failure dicts from :func:`check_pages`.
        installed_commit: The installed commit sha.
        origin_commit: The ``origin/main`` commit sha.
    """
    _not_written("vl5-write-validation")


def write_heal_evidence(failures: list[dict[str, Any]]) -> str:
    """Write a heal evidence file on validation failure.

    Writes a JSON file named ``{HEAL_EVIDENCE_PREFIX}<timestamp>.json``
    containing the failures list. Returns the file path.

    Args:
        failures: The list of failure dicts.

    Returns:
        The path to the written heal evidence file.
    """
    _not_written("vl6-heal-evidence")


def main(argv: list[str] | None = None) -> None:
    """Run one validation pass after an install.

    Reads the installed commit, fetches page states from Brain, loads merged
    items from the ledger, checks pages, writes validation JSON, and writes
    heal evidence on failure.

    Args:
        argv: Command-line arguments (for testing).
    """
    _not_written("vl7-main")
