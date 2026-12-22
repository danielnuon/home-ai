"""Tests for required CLI arguments --ledger and --patterns (ig24t-required-rules).

Verifies that omitting --ledger or --patterns causes argparse to exit with code 2.
"""

from pathlib import Path

import pytest

from tests.aiplatform.test_integrator_cli_rejections import (
    _patch_sentinels,
    ig,
)


@pytest.mark.parametrize("omitted", ["--ledger", "--patterns"])
def test_required_args_missing(
    omitted: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Omitting --ledger or --patterns should cause SystemExit(2)."""
    sentinels = _patch_sentinels(monkeypatch)
    status_file = str(tmp_path / "status.json")
    patterns_file = str(tmp_path / "patterns.txt")
    ledger_file = str(tmp_path / "ledger.json")
    args = {
        "--repo": "example/project",
        "--status": status_file,
        "--ledger": ledger_file,
        "--patterns": patterns_file,
    }
    args.pop(omitted)
    argv = []
    for k, v in args.items():
        argv.append(k)
        argv.append(v)
    with pytest.raises(SystemExit, match="2") as exc_info:
        ig.main(argv)
    assert exc_info.value.code == 2
    _, err = capsys.readouterr()
    assert omitted in err
    for s in sentinels:
        assert not s.called
    assert list(tmp_path.iterdir()) == []
