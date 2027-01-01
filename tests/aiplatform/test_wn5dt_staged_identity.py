"""Staged identity: reject report replacement after the temp file identity changes."""

import os
import sys
from pathlib import Path

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))
import work_items as wi  # noqa: E402


def test_plain_write(tmp_path: Path) -> None:
    """Plain write succeeds when no one interferes with the staged file."""
    report = tmp_path / "report.txt"
    report.write_text("old", encoding="utf-8")
    wi.write_file(report, "new")
    assert report.read_text(encoding="utf-8") == "new"


def _make_proxy(real_os, case, tmp_path):
    """Proxy that intercepts os.stat with dir_fd and runs ``case`` before delegating."""

    class Proxy:
        def __getattr__(self, name):
            return getattr(real_os, name)

        def stat(self, path, *args, dir_fd=None, **kwargs):
            if dir_fd is not None:
                assert os.path.samestat(real_os.fstat(dir_fd), tmp_path.stat())
                rel = Path(path)
                assert not rel.is_absolute()
                full = tmp_path / rel
                if full.exists():
                    _intercept(real_os, case, full, tmp_path)
            return real_os.stat(path, *args, dir_fd=dir_fd, **kwargs)

    return Proxy()


def _intercept(real_os, case, full, tmp_path):
    """Apply the injected change to the staged file."""
    if case == 1:
        real_os.link(str(full), str(tmp_path / "extra"))
    elif case == 2:
        real_os.rename(str(full), str(tmp_path / "saved"))
        full.write_text("replaced", encoding="utf-8")
    elif case == 3:
        real_os.rename(str(full), str(tmp_path / "saved"))
        real_os.symlink("saved", str(full))


@pytest.mark.parametrize("case", [1, 2, 3])
def test_changed_entry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: int) -> None:
    """The staged file identity changed; write_file must raise OSError."""
    report = tmp_path / "report.txt"
    old = "original content"
    report.write_text(old, encoding="utf-8")
    new = "brand new content"
    proxy = _make_proxy(os, case, tmp_path)
    monkeypatch.setattr(wi, "os", proxy)
    with pytest.raises(OSError):
        wi.write_file(report, new)
    assert report.read_text(encoding="utf-8") == old
    assert not report.is_symlink()
    saved = tmp_path / "saved"
    extra = tmp_path / "extra"
    staged = tmp_path / f".{report.name}.tmp"
    assert not staged.exists()
    if case == 1:
        assert extra.read_text(encoding="utf-8") == new
    else:
        assert saved.read_text(encoding="utf-8") == new
    items = set(tmp_path.iterdir())
    if case == 1:
        assert items == {report, extra}
    else:
        assert items == {report, saved}
