"""Tests for export format validation in the validator (task vl11t-export-matrix)."""

import json
from pathlib import Path

from tests.aiplatform.test_factory_validator_main import _load_module, vl


def _make_export(
    tmp_path: Path,
    format_val: int | None,
    live: bool | None,
    commit: str | None,
    areas: list[dict[str, str]] | None = None,
) -> None:
    """Write a synthetic build export JSON to the patched BUILD_EXPORT path."""
    data: dict = {}
    if format_val is not None:
        data["format"] = format_val
    if live is not None:
        data["live"] = live
    if commit is not None:
        data["commit"] = commit
    if areas is not None:
        data["areas"] = areas
    else:
        data["areas"] = [{"path": "/page1", "status": "built"}]
    export_file = tmp_path / "build.json"
    export_file.write_text(json.dumps(data))
    vl.BUILD_EXPORT = str(export_file)


def test_version_1_matching_commit_live_true_yields_one_row(tmp_path: Path) -> None:
    """Version 1, matching commit, live True yields one row."""
    installed = "a" * 40
    _load_module(tmp_path, commit=installed, build_export=None)
    _make_export(
        tmp_path,
        format_val=1,
        live=True,
        commit=installed,
        areas=[{"path": "/page1", "status": "built"}],
    )
    result = vl._areas(installed)
    assert len(result) == 1
    assert result[0]["path"] == "/page1"
    assert result[0]["status"] == "built"


def test_unsupported_format_yields_no_rows(tmp_path: Path) -> None:
    """Unsupported format version yields no rows."""
    installed = "a" * 40
    _load_module(tmp_path, commit=installed, build_export=None)
    _make_export(
        tmp_path,
        format_val=2,
        live=True,
        commit=installed,
        areas=[{"path": "/page1", "status": "built"}],
    )
    result = vl._areas(installed)
    assert result == []


def test_missing_format_with_commit_yields_no_rows(tmp_path: Path) -> None:
    """Export has commit but missing format: no rows."""
    installed = "a" * 40
    _load_module(tmp_path, commit=installed, build_export=None)
    _make_export(
        tmp_path,
        format_val=None,
        live=True,
        commit=installed,
        areas=[{"path": "/page1", "status": "built"}],
    )
    result = vl._areas(installed)
    assert result == []


def test_missing_live_with_format_and_commit_yields_no_rows(tmp_path: Path) -> None:
    """Export with format and commit but missing live key: no rows."""
    installed = "a" * 40
    _load_module(tmp_path, commit=installed, build_export=None)
    _make_export(
        tmp_path,
        format_val=1,
        live=None,
        commit=installed,
        areas=[{"path": "/page1", "status": "built"}],
    )
    result = vl._areas(installed)
    assert result == []


def test_live_false_yields_no_rows(tmp_path: Path) -> None:
    """Export with live False yields no rows."""
    installed = "a" * 40
    _load_module(tmp_path, commit=installed, build_export=None)
    _make_export(
        tmp_path,
        format_val=1,
        live=False,
        commit=installed,
        areas=[{"path": "/page1", "status": "built"}],
    )
    result = vl._areas(installed)
    assert result == []


def test_mismatched_commit_yields_no_rows(tmp_path: Path) -> None:
    """Mismatched commit yields no rows."""
    installed = "a" * 40
    _load_module(tmp_path, commit=installed, build_export=None)
    _make_export(
        tmp_path,
        format_val=1,
        live=True,
        commit="b" * 40,
        areas=[{"path": "/page1", "status": "built"}],
    )
    result = vl._areas(installed)
    assert result == []


def test_legacy_without_format_and_commit_is_accepted(tmp_path: Path) -> None:
    """Legacy export without format and commit keys is accepted."""
    installed = "a" * 40
    _load_module(tmp_path, commit=installed, build_export=None)
    _make_export(
        tmp_path,
        format_val=None,
        live=None,
        commit=None,
        areas=[{"path": "/page1", "status": "built"}],
    )
    result = vl._areas(installed)
    assert len(result) == 1
    assert result[0]["path"] == "/page1"
    assert result[0]["status"] == "built"


def test_bool_format_true_yields_no_rows(tmp_path: Path) -> None:
    """JSON true as format is rejected even though bool is subclass of int."""
    installed = "a" * 40
    _load_module(tmp_path, commit=installed, build_export=None)
    _make_export(
        tmp_path,
        format_val=True,
        live=True,
        commit=installed,
        areas=[{"path": "/page1", "status": "built"}],
    )
    result = vl._areas(installed)
    assert result == []


def test_float_format_1_0_yields_no_rows(tmp_path: Path) -> None:
    """JSON 1.0 as format is rejected because it is float, not int."""
    installed = "a" * 40
    _load_module(tmp_path, commit=installed, build_export=None)
    _make_export(
        tmp_path,
        format_val=1.0,
        live=True,
        commit=installed,
        areas=[{"path": "/page1", "status": "built"}],
    )
    result = vl._areas(installed)
    assert result == []


def test_string_format_1_yields_no_rows(tmp_path: Path) -> None:
    """JSON string "1" as format is rejected because it is not int."""
    installed = "a" * 40
    _load_module(tmp_path, commit=installed, build_export=None)
    _make_export(
        tmp_path,
        format_val="1",
        live=True,
        commit=installed,
        areas=[{"path": "/page1", "status": "built"}],
    )
    result = vl._areas(installed)
    assert result == []
