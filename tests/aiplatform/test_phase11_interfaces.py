"""Pins the Phase 11 interfaces that queued local-agent tasks fill in (decision 235).

Queue tasks write function bodies only. On 2026-12-10 two task chains rewrote the interface
instead (constants, docstrings, and the ``may_push`` guard), and their own tests passed. Every
spec that touches these modules runs this file, so such a rewrite fails in the queue.
Changing an interface on purpose is Claude's job: update the pins in the same change.
"""

import dataclasses
import hashlib
import importlib
import inspect
import re

import pytest

from aiplatform.development import docs_checks, forge

DOCSTRINGS = {
    ("aiplatform.development.docs_checks", "split_frontmatter"): "25d55c5b18275935",
    ("aiplatform.development.docs_checks", "frontmatter_problems"): "89a4afc8badd3188",
    ("aiplatform.development.docs_checks", "headings"): "052b77240830ab50",
    ("aiplatform.development.docs_checks", "missing_sections"): "8c51896329526893",
    ("aiplatform.development.docs_checks", "adr_numbering_problems"): "42b3a72bf89f64c9",
    ("aiplatform.development.forge", "valid_slug"): "76fa333088058617",
    ("aiplatform.development.forge", "may_push"): "fdbbff889aa497c7",
    ("aiplatform.development.forge", "MockForge.create_repo"): "42b346b171c2ff7f",
    ("aiplatform.development.forge", "MockForge.push"): "d18b436fa59f9e24",
    ("aiplatform.development.forge", "MockForge.open_pull"): "1400741d78c73417",
    ("aiplatform.development.forge", "MockForge.set_status"): "fcb038edafbe136a",
    ("aiplatform.development.forge", "MockForge.mirror_merged"): "9f033fc4aa16e744",
    ("aiplatform.development.forge", "MockForge.archive"): "41b949163710fb7b",
    ("aiplatform.pipeline_engine.work_item_ops", "item_summary"): "63f786fda4f03ba1",
    ("aiplatform.pipeline_engine.work_item_ops", "item_detail"): "12dd826317478295",
    ("control_center.backends.engine.work_items", "stage_rail"): "10a4a8844065c0a5",
    ("control_center.backends.engine.work_items", "to_work_item"): "90794fd5da893889",
    ("control_center.backends.engine.work_items", "to_item_detail"): "e5505f7ca6aa004c",
    ("aiplatform.development.slop_check", "comments"): "f2bdaabb7ef745e9",
    ("aiplatform.development.slop_check", "narration"): "466d99b78a561873",
    ("aiplatform.development.slop_check", "restating_comments"): "7da8a6ddb95f602d",
    ("aiplatform.development.slop_check", "todos_without_id"): "f0fbe37d48a3c2b2",
    ("aiplatform.development.slop_check", "broad_excepts"): "e3aa24811dc66b92",
    ("aiplatform.development.slop_check", "forwarding_wrappers"): "7b512f46d470f896",
    ("aiplatform.development.slop_check", "check_source"): "3fc63fc5166389a1",
    ("aiplatform.development.slop_check", "check_files"): "cacf8e33c3006349",
}
"""sha256 prefix of each public docstring as Claude wrote it."""

CONSTANTS = {
    ("aiplatform.development.docs_checks", "DOC_TYPES"): "c7d9f67736e14504",
    ("aiplatform.development.docs_checks", "DOC_STATUSES"): "63eeef9b3ef74024",
    ("aiplatform.development.docs_checks", "REQUIRED_KEYS"): "ddc97d399fb09ead",
    ("aiplatform.development.docs_checks", "LIST_KEYS"): "d8053b70f9428d2f",
    ("aiplatform.development.docs_checks", "TEMPLATE_SECTIONS"): "bd55d7c173c9f6f1",
    ("aiplatform.development.forge", "STATUS_STATES"): "ed2ccb6f83f8957a",
    ("aiplatform.development.forge", "UNPUSHED_PREFIXES"): "f71f94b4acbcb9e6",
    ("aiplatform.development.docs_checks", "DATE"): "ae418acbf2f7af77",
    ("aiplatform.development.docs_checks", "ADR_ID"): "d68e37a5f66816e8",
    ("aiplatform.development.forge", "SLUG"): "7d934e7c8016740e",
    ("aiplatform.development.slop_check", "RULES"): "569d20da2dfac12c",
    ("aiplatform.development.slop_check", "NARRATION"): "e4e3d0d20d88972e",
    ("aiplatform.development.slop_check", "STOPWORDS"): "5f32303b5a04fe78",
    ("aiplatform.development.slop_check", "BROAD"): "57309c2b15e8e1c5",
    ("aiplatform.development.slop_check", "TODO_MARK"): "9b130683fd0cbc1e",
    ("aiplatform.development.slop_check", "TODO_WITH_ID"): "53b62ab810031950",
}
"""sha256 prefix of ``repr`` of each constant (frozensets sorted, regexes by pattern)."""


def _resolve(module: str, name: str) -> object:
    """The object ``name`` (dotted inside the module) of ``module``."""
    obj: object = importlib.import_module(module)
    for part in name.split("."):
        obj = getattr(obj, part)
    return obj


def _digest(value: object) -> str:
    """The pin digest of a value."""
    return hashlib.sha256(str(value).encode()).hexdigest()[:16]


@pytest.mark.parametrize(("module", "name"), sorted(DOCSTRINGS))
def test_docstrings_are_unchanged(module: str, name: str) -> None:
    """A task writes the body only; the contract in the docstring stays Claude's."""
    assert _digest(inspect.getdoc(_resolve(module, name)) or "") == DOCSTRINGS[(module, name)]


@pytest.mark.parametrize(("module", "name"), sorted(CONSTANTS))
def test_constants_are_unchanged(module: str, name: str) -> None:
    """Vocabularies, templates and patterns stay as the spec set them."""
    value = _resolve(module, name)
    if isinstance(value, frozenset):
        value = sorted(value)
    pattern = getattr(value, "pattern", None)
    assert _digest(repr(pattern if pattern is not None else value)) == CONSTANTS[(module, name)]


def test_brain_card_statuses_are_unchanged() -> None:
    """The card status vocabulary stays as Claude set it."""
    from control_center.backends.engine.work_items import STATE_STATUS

    assert _digest(repr(sorted(STATE_STATUS.items()))) == "9de7ca268295c47d"


def test_brain_item_page_vocabulary_is_unchanged() -> None:
    """The item page's gate names, gate states and stage words stay as Claude set them."""
    from control_center.backends.engine import work_items

    assert _digest(repr(sorted(work_items.GATE_NAMES.items()))) == "896e24ba67c36a19"
    assert _digest(repr(sorted(work_items.GATE_STATE.items()))) == "4888c11b5fad5c31"
    assert _digest(repr(sorted(work_items.STAGE_TEXT.items()))) == "33243eebb425e10c"


def test_forge_shapes_are_unchanged() -> None:
    """The mock forge's records keep the fields the mirror code relies on."""
    assert [f.name for f in dataclasses.fields(forge.PullRequest)] == [
        "number", "head", "base", "title", "head_commit", "state", "statuses",
    ]  # fmt: skip
    assert [f.name for f in dataclasses.fields(forge.MockRepo)] == [
        "slug", "private", "branches", "pulls", "archived",
    ]  # fmt: skip
    assert not dataclasses.is_dataclass(forge.MockForge)


def test_may_push_guard_is_intact() -> None:
    """The class check stays fail closed (it was once replaced by a stub)."""
    assert forge.may_push("internal", "main")
    assert not forge.may_push("restricted", "main")
    assert not forge.may_push("internal", "refs/snapshots/x")


def test_docs_checks_is_still_a_closed_parser() -> None:
    """The parser module imports no YAML library and evaluates nothing."""
    source = inspect.getsource(docs_checks)
    assert "yaml" not in source.lower().replace("pyyaml", "")
    assert "eval(" not in source
    assert "exec(" not in source


def test_slop_check_never_runs_the_source() -> None:
    """The slop check reads source with tokenize and ast only; it never imports or runs it."""
    from aiplatform.development import slop_check

    source = inspect.getsource(slop_check)
    for banned in (r"(?<![\w.])eval\(", r"(?<![\w.])exec\(", r"(?<![\w.])compile\(", "importlib",
                   "__import__", "subprocess"):  # fmt: skip
        assert not re.search(banned, source), banned
