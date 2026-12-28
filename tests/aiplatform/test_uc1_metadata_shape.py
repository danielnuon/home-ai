"""Synthetic contract tests for rejected vault journal metadata shapes."""

import json
from pathlib import Path

import pytest

from aiplatform.aivault.changes import ChangeError, Edit
from tests.aiplatform.test_uc1a_read_and_save import _build_vault, _make_change


def _write_change_record(vault: Path, change_id: str, data: dict) -> None:
    """Write a raw JSON change record to the vault's changes folder."""
    folder = vault / "_system" / "changes"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{change_id}.json").write_text(json.dumps(data))


def _make_valid_record(change_id: str = "chg-20250101-000000-aaaaaa") -> dict:
    """Return a valid JSON-serialisable change record dict."""
    return {
        "version": 1,
        "id": change_id,
        "at": "2025-01-01T00:00:00+00:00",
        "actor": "owner",
        "kind": "edit",
        "cls": "public",
        "edits": [{"rel": "notes/hello.md", "before": None, "after": "hello"}],
        "action": "",
        "undoes": "",
        "state": "started",
    }


class TestValidRoundTrip:
    """Valid change record round-trips without error."""

    def test_valid_round_trip(self, tmp_path: Path) -> None:
        """A valid record is saved and loaded successfully."""
        vault = _build_vault(tmp_path)
        change = _make_change(
            change_id="chg-20250101-000000-aaaaaa",
            edits=(Edit("notes/hello.md", None, "hello world"),),
        )
        from aiplatform.aivault.changes import load, save

        save(vault, change)
        result = load(vault, "chg-20250101-000000-aaaaaa")
        assert result.id == "chg-20250101-000000-aaaaaa"


class TestMalformedRecords:
    """Malformed or mismatched metadata must raise ChangeError with cause None."""

    @pytest.mark.parametrize(
        "data_fn",
        [
            lambda: {"edits": [], "id": "chg-20250101-000000-aaaaaa"},
            lambda: [1, 2, 3],
            lambda: {**_make_valid_record(), "version": True},
            lambda: {**_make_valid_record(), "version": 2},
            lambda: {
                **_make_valid_record(),
                "actor": "unknown_actor",
            },
            lambda: {
                **_make_valid_record(),
                "kind": "unknown_kind",
            },
            lambda: {
                **_make_valid_record(),
                "state": "unknown_state",
            },
            lambda: {
                **_make_valid_record(),
                "cls": "unknown_class",
            },
            lambda: {
                "version": 1,
                "id": "chg-20250101-000000-aaaaaa",
                "at": "2025-01-01T00:00:00+00:00",
                "actor": "owner",
                "kind": "edit",
                "cls": "public",
                "action": "",
                "undoes": "",
                "state": "started",
            },
            lambda: {
                **_make_valid_record(),
                "extra_key": "extra_value",
            },
            lambda: _make_valid_record("chg-20250101-000000-bbbbbb"),
            lambda: {
                **_make_valid_record(),
                "action": "INVALID ACTION!",
            },
            lambda: {
                **_make_valid_record(),
                "undoes": "MALFORMED UNDOS!",
            },
        ],
        ids=[
            "missing_keys",
            "root_is_list",
            "version_is_true",
            "version_is_2",
            "unknown_actor",
            "unknown_kind",
            "unknown_state",
            "unknown_class",
            "missing_key",
            "extra_key",
            "id_different_from_requested",
            "malformed_action",
            "malformed_undoes",
        ],
    )
    def test_malformed_load_raises_change_error(
        self, tmp_path: Path, data_fn, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Each malformed record raises ChangeError with cause None."""
        vault = _build_vault(tmp_path)
        change_id = "chg-20250101-000000-aaaaaa"
        data = data_fn()
        _write_change_record(vault, change_id, data)

        from aiplatform.aivault.changes import load

        with pytest.raises(ChangeError, match=r"That change's record can't be read.") as exc:
            load(vault, change_id)
        assert exc.value.__cause__ is None
        assert "secret-sentinel" not in str(exc.value)


class TestSecretSentinelPreserved:
    """A valid record with secret-sentinel survives save/load and modification."""

    def test_secret_sentinel_in_valid_record(self, tmp_path: Path) -> None:
        """A valid record containing secret-sentinel is saved and loaded."""
        vault = _build_vault(tmp_path)
        change = _make_change(
            change_id="chg-20250101-000000-aaaaaa",
            edits=(Edit("notes/secret.md", None, "secret-sentinel"),),
        )
        from aiplatform.aivault.changes import load, save

        save(vault, change)
        result = load(vault, "chg-20250101-000000-aaaaaa")
        assert result.id == "chg-20250101-000000-aaaaaa"

    def test_modify_saved_record_with_json(self, tmp_path: Path) -> None:
        """After saving, modify ONLY the JSON file using json.loads/dumps."""
        vault = _build_vault(tmp_path)
        change = _make_change(
            change_id="chg-20250101-000000-aaaaaa",
            edits=(Edit("notes/secret.md", None, "secret-sentinel"),),
        )
        from aiplatform.aivault.changes import save

        save(vault, change)
        folder = vault / "_system" / "changes"
        filepath = folder / "chg-20250101-000000-aaaaaa.json"
        text = filepath.read_text()
        data = json.loads(text)
        data["edits"][0]["after"] = "modified"
        filepath.write_text(json.dumps(data))

        from aiplatform.aivault.changes import load

        result = load(vault, "chg-20250101-000000-aaaaaa")
        assert result.edits[0].after == "modified"
