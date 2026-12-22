"""Tests for required --repo and --status CLI arguments (ig23t-required-source).

Verifies that omitting --repo or --status causes argparse to exit with code 2.
"""

from pathlib import Path

import pytest

from tests.aiplatform.test_integrator_cli_rejections import (
    _patch_sentinels,
    ig,
)


@pytest.mark.parametrize("omitted", ["--repo", "--status"])
def test_required_source_missing(
    omitted: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Omitting --repo or --status should cause SystemExit(2) with the option in stderr."""
    sentinels = _patch_sentinels(monkeypatch)
    opts = {
        "--repo": "example/project",
        "--status": str(tmp_path / "status.json"),
        "--ledger": str(tmp_path / "ledger.json"),
        "--patterns": str(tmp_path / "patterns.txt"),
    }
    opts.pop(omitted)
    argv = [item for pair in opts.items() for item in pair]
    with pytest.raises(SystemExit) as exc_info:
        ig.main(argv)
    assert exc_info.value.code == 2
    err = capsys.readouterr().err
    assert omitted in err
    for s in sentinels:
        assert not s.called
    assert list(tmp_path.iterdir()) == []
