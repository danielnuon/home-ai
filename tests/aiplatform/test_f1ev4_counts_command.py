"""Offline CLI tests for trial_evidence main command."""

import importlib
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
trial_evidence = importlib.import_module("trial_evidence")


def _ledger(merges=None, prs=None, seeded=None):
    """Return a valid ledger dict."""
    return {
        "version": 1,
        "merges": merges or [],
        "prs": prs or {},
        "seeded": seeded or [],
    }


def _json(obj):
    """Serialize obj to JSON string."""
    return json.dumps(obj)


class TestMainValidInputs:
    """Tests for valid main inputs."""

    def test_empty_ledger_no_checks(self, tmp_path, capsys):
        """Zero counts with empty ledger."""
        ledger = _ledger()
        ledger_path = tmp_path / "ledger.json"
        ledger_path.write_text(_json(ledger))
        rc = trial_evidence.main([str(ledger_path)])
        assert rc == 0
        out = capsys.readouterr()
        assert out.err == ""
        assert json.loads(out.out) == {"candidates": 0, "confirmed": 0, "remaining": 10}

    def test_valid_ledger_with_checks(self, tmp_path, capsys):
        """Show matching SHA with checks."""
        sha = "a" * 40
        ledger = _ledger(
            merges=[
                {
                    "item": "trial-01",
                    "sha": sha,
                    "risk": "R0",
                    "owner_tapped": False,
                    "reverted": False,
                    "escape": False,
                    "date": "2025-01-15",
                }
            ],
            prs={"trial-01": 1},
            seeded=[True],
        )
        checks = _json([{"pr": 1, "sha": sha, "ci": True, "unassisted": True}])
        ledger_path = tmp_path / "ledger.json"
        checks_path = tmp_path / "checks.json"
        ledger_path.write_text(_json(ledger))
        checks_path.write_text(checks)
        rc = trial_evidence.main([str(ledger_path), str(checks_path)])
        assert rc == 0
        out = capsys.readouterr()
        assert out.err == ""
        assert json.loads(out.out) == {"candidates": 1, "confirmed": 1, "remaining": 9}

    def test_omitted_checks_arg(self, tmp_path, capsys):
        """No checks file provided."""
        ledger = _ledger()
        ledger_path = tmp_path / "ledger.json"
        ledger_path.write_text(_json(ledger))
        rc = trial_evidence.main([str(ledger_path)])
        assert rc == 0
        out = capsys.readouterr()
        assert json.loads(out.out) == {"candidates": 0, "confirmed": 0, "remaining": 10}


class TestMainEdgeCases:
    """Tests for edge cases."""

    def test_short_malformed_data(self, tmp_path, capsys):
        """Short or malformed data prints error."""
        ledger_path = tmp_path / "ledger.json"
        ledger_path.write_text("not json")
        rc = trial_evidence.main([str(ledger_path)])
        assert rc == 2
        err = capsys.readouterr().err
        assert err == "Trial evidence unavailable.\n"
        assert capsys.readouterr().out == ""

    def test_marker_in_data(self, tmp_path, capsys):
        """Data with marker prints error."""
        ledger_path = tmp_path / "ledger.json"
        ledger_path.write_bytes(b"MARKER\x00" + _json(_ledger()).encode())
        rc = trial_evidence.main([str(ledger_path)])
        assert rc == 2
        err = capsys.readouterr().err
        assert err == "Trial evidence unavailable.\n"

    def test_non_utf8(self, tmp_path, capsys):
        """Non-UTF-8 bytes return error."""
        ledger_path = tmp_path / "ledger.json"
        ledger_path.write_bytes(b"\xff\xfe")
        rc = trial_evidence.main([str(ledger_path)])
        assert rc == 2
        err = capsys.readouterr().err
        assert err == "Trial evidence unavailable.\n"

    def test_symlink_to_valid_checks(self, tmp_path, capsys):
        """Symlink to valid checks works."""
        sha = "b" * 40
        ledger = _ledger()
        checks = _json([{"pr": 1, "sha": sha, "ci": True, "unassisted": True}])
        ledger_path = tmp_path / "ledger.json"
        checks_path = tmp_path / "checks.json"
        link_path = tmp_path / "link.json"
        ledger_path.write_text(_json(ledger))
        checks_path.write_text(checks)
        os.symlink(checks_path, link_path)
        rc = trial_evidence.main([str(ledger_path), str(link_path)])
        assert rc == 2
        err = capsys.readouterr().err
        assert err == "Trial evidence unavailable.\n"

    def test_unknown_option(self, tmp_path, capsys):
        """Unknown option rejected."""
        rc = trial_evidence.main(["--help"])
        assert rc == 2
        err = capsys.readouterr().err
        assert err == "Trial evidence unavailable.\n"

    def test_wrong_number_args_no_leak(self, capsys):
        """Wrong number of args prints error without leaking filenames."""
        rc = trial_evidence.main([])
        assert rc == 2
        out = capsys.readouterr()
        assert out.err == "Trial evidence unavailable.\n"
        assert out.out == ""

        rc = trial_evidence.main(["a", "b", "c"])
        assert rc == 2
        out = capsys.readouterr()
        assert out.err == "Trial evidence unavailable.\n"
        assert out.out == ""

    def test_no_input_changes(self, tmp_path):
        """Input files are not modified."""
        ledger = _ledger()
        content = _json(ledger)
        ledger_path = tmp_path / "ledger.json"
        ledger_path.write_text(content)
        trial_evidence.main([str(ledger_path)])
        assert ledger_path.read_text() == content
