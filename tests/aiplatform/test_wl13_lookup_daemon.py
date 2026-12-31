"""The web lookup daemon's start, and that every installer list knows it (wl13)."""

import json
import plistlib
import re
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from aiplatform.egress_proxy import __main__ as proxy_main
from aiplatform.release.impact import BY_LABEL, assess
from aiplatform.web_lookup import __main__ as daemon
from aiplatform.web_lookup import service, transport

ROOT = Path(__file__).parents[2]
LABEL = "com.aiplatform.web-lookup"
UIDS = {"aiportal": 466, "aitools": 462, "aiegress": 465, "someone": 999}


@pytest.fixture
def served(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Start nothing; keep what the server was given."""
    kept: dict[str, Any] = {}

    class Server:
        """Stands in for the socket server."""

        def __init__(self, path: Path, handler: Any, **more: Any) -> None:
            kept.update(path=path, service=handler.__self__, handler=handler.__name__, **more)

        def serve_forever(self) -> None:
            """Say that it would have served."""
            kept["served"] = True

    monkeypatch.setattr(daemon, "JsonLineServer", Server)
    monkeypatch.setattr(daemon, "ProxyFetch", lambda: "the proxy")
    monkeypatch.setattr(daemon, "AuditClient", lambda path: f"audit at {path}")
    monkeypatch.setattr(daemon.pwd, "getpwnam", lambda name: SimpleNamespace(pw_uid=UIDS[name]))
    return kept


def test_it_serves_brain_only_through_the_proxy(served: dict[str, Any], tmp_path: Path) -> None:
    """The defaults: Brain's account, the fixed socket, a cap on connections."""
    assert daemon.main(["--config", str(tmp_path / "none.json")]) == 0
    lookups = served["service"]
    assert served["served"] and served["handler"] == "handle"
    assert served["path"] == service.SOCKET
    assert (served["limits"].idle_timeout, served["limits"].max_connections) == (30.0, 4)
    assert lookups.callers == frozenset({466})
    assert (lookups.fetch, lookups.today) == ("the proxy", date.today)
    assert lookups.audit == f"audit at {daemon.AUDIT_SOCKET}"
    assert (lookups.home_place, lookups.search_on, lookups.town_in_searches) == ("", True, False)


def test_it_takes_the_config_and_the_options(served: dict[str, Any], tmp_path: Path) -> None:
    """Each value of the config lands in its own field."""
    config = tmp_path / "web-lookup.json"
    form = {"version": 1, "home_place": "Oakenford", "search": False, "town_in_searches": True}
    config.write_text(json.dumps(form))
    socket = tmp_path / "s.sock"
    daemon.main(["--config", str(config), "--socket", str(socket), "--allow-user", "someone",
                 "--audit-socket", "/made/up"])  # fmt: skip
    lookups = served["service"]
    assert (lookups.home_place, lookups.search_on, lookups.town_in_searches) == (
        "Oakenford",
        False,
        True,
    )
    assert (served["path"], lookups.callers) == (socket, frozenset({999}))
    assert lookups.audit == "audit at /made/up"


def test_the_proxy_gives_tokens_to_the_tool_server_and_the_lookup_daemon(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Brain is not among them, and the lookup daemon can only have its own three hosts."""
    kept: dict[str, Any] = {}

    def serve(_path: Path, handler: Any, **_more: Any) -> Any:
        """Keep the handler of the control socket."""
        kept["ask"] = handler
        return idle

    idle = SimpleNamespace(start_in_thread=lambda: None, serve_forever=lambda: None)
    monkeypatch.setattr(proxy_main, "JsonLineServer", serve)
    monkeypatch.setattr(proxy_main, "EgressServer", lambda *_a: idle)
    monkeypatch.setattr(proxy_main.pwd, "getpwnam", lambda n: SimpleNamespace(pw_uid=UIDS[n]))
    policy = ROOT / "config" / "policy.yaml"
    proxy_main.main(["--policy", str(policy), "--control", str(tmp_path / "c.sock")])

    def may(name: str, profile: str) -> bool:
        return bool(kept["ask"](UIDS[name], {"op": "issue", "profile": profile})["ok"])

    profiles = ("lookup", "research", "registries", "none")
    assert [may("aitools", p) for p in profiles] == [True, True, True, False]
    assert [may("aiegress", p) for p in profiles] == [True, False, False, False]
    assert not may("aiportal", transport.PROFILE)
    assert proxy_main.ONLY["aiegress"] == {transport.PROFILE}


def test_the_launchd_file_runs_the_module_as_its_own_account() -> None:
    """Isolated Python, the proxy's account, and its own logs."""
    plist = plistlib.loads((ROOT / "launchd" / f"{LABEL}.plist").read_bytes())
    assert plist["Label"] == LABEL
    assert (plist["UserName"], plist["GroupName"]) == ("aiegress", "aiegress")
    assert plist["ProgramArguments"][1:] == ["-I", "-m", "aiplatform.web_lookup"]
    assert plist["RunAtLoad"] is plist["KeepAlive"] is True
    for key in ("StandardOutPath", "StandardErrorPath"):
        assert plist[key].startswith("/var/log/aiplatform/web-lookup/")


def test_every_list_of_services_knows_it() -> None:
    """The installer, the updater, the watchdog and the folders."""
    install = (ROOT / "scripts/install/install.sh").read_text()
    labels = re.search(r"^P3_LABELS=\((.*)\)$", install, re.MULTILINE)
    assert labels and LABEL in labels.group(1).split()
    entry = BY_LABEL[LABEL]
    assert (entry.entry, entry.phase, entry.domain) == ("aiplatform.web_lookup", 3, "system")
    watched = json.loads((ROOT / "config/watchdog.json").read_text())["services"]
    assert {"name": "web-lookup", "label": LABEL} in watched
    isolation = (ROOT / "scripts/phase3/install-isolation.sh").read_text()
    loop = re.search(r"^for daemon in (.*); do$", isolation, re.MULTILINE)
    assert loop and "web-lookup" in loop.group(1).split()
    folder = re.escape(str(service.SOCKET.parent))
    assert re.search(rf"^mkdirp {folder}\s+aiegress aiegress 755$", isolation, re.MULTILINE)
    log = "/var/log/aiplatform/web-lookup"
    assert re.search(rf"^mkdirp {log}\s+aiegress aiegress 700$", isolation, re.MULTILINE)


def test_an_update_of_the_lookup_code_restarts_the_daemon() -> None:
    """Otherwise a fix to what may leave the Mac would sit there unused."""
    changed = ["src/aiplatform/web_lookup/transport.py"]
    assert LABEL in assess(ROOT / "src", changed).services


def test_the_runbooks_town_command_writes_what_the_daemon_reads(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The command is run here with the file in another place."""
    runbook = (ROOT / "scripts/install/RUNBOOK.md").read_text()
    code = re.search(r"python -I -c '(import json, pathlib; from .*?)'\n", runbook)
    assert code
    target = tmp_path / "web-lookup.json"
    script = code.group(1).replace(str(service.CONFIG), str(target))
    script = script.replace("load_config()", f"load_config(pathlib.Path({str(target)!r}))")
    for answers, saved in ((["Oakenford", "y"], True), (["Oakenford", ""], False)):
        replies = iter(answers)
        monkeypatch.setattr("builtins.input", lambda _q, replies=replies: next(replies))
        exec(script, {})  # noqa: S102 the runbook's own text
        assert service.load_config(target) == ("Oakenford", True, saved)
        assert capsys.readouterr().out == "Saved\n"
    for bad in ("x" * 61, ""):
        monkeypatch.setattr("builtins.input", lambda _q, bad=bad: bad)
        exec(script, {})  # noqa: S102 the runbook's own text
        assert capsys.readouterr().out.startswith("Not accepted")
