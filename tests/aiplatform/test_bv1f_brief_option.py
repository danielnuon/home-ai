"""Tests for the --brief-user option in aivault's __main__ module."""

import argparse
from typing import Any

import pytest

from aiplatform.aivault.__main__ import main


class _BriefSentinel(Exception):
    """Private sentinel exception raised after parse_args to stop further execution."""

    def __init__(self, namespace: argparse.Namespace) -> None:
        """Store the parsed namespace on the sentinel."""
        self.namespace = namespace


@pytest.fixture
def monkey_patch_parse_args(monkeypatch: pytest.MonkeyPatch) -> None:
    """Replace parse_args so it captures the namespace then raises the sentinel."""
    parser_class = argparse.ArgumentParser
    original_parse_args = parser_class.parse_args

    def wrapped_parse_args(self: Any, argv: list[str] | None = None) -> Any:
        ns = original_parse_args(self, argv)
        raise _BriefSentinel(ns)

    monkeypatch.setattr(parser_class, "parse_args", wrapped_parse_args)


def test_default_brief_user_is_root(monkey_patch_parse_args: None) -> None:
    """No arguments gives brief_user='root'."""
    with pytest.raises(_BriefSentinel) as exc_info:
        main([])
    ns = exc_info.value.namespace
    assert ns.brief_user == "root"


def test_brief_user_with_explicit_name(monkey_patch_parse_args: None) -> None:
    """--brief-user with an explicit example name selects it."""
    with pytest.raises(_BriefSentinel) as exc_info:
        main(["--brief-user", "scheduler"])
    ns = exc_info.value.namespace
    assert ns.brief_user == "scheduler"


def test_brief_user_empty_string_disables_it(monkey_patch_parse_args: None) -> None:
    """--brief-user followed by the empty string disables it."""
    with pytest.raises(_BriefSentinel) as exc_info:
        main(["--brief-user", ""])
    ns = exc_info.value.namespace
    assert ns.brief_user == ""
