"""Passkey-approved releases (C18, R-37; decision 225): the gate, the applier and the watcher.

25.1, Config applier suite rows covered here: a release without a valid passkey assertion is
refused; valid releases are applied and audited; a release beyond what Brain may install (one
that changes the desk's files) is refused with the reason; a failed check rolls back.
"""

import json
import subprocess
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization

from aiplatform import control_records
from aiplatform.approval_gate.gate import SIGNING_KEY_NAME, GateError
from aiplatform.approval_gate.server import GateServer
from aiplatform.release.applier import Applier, ApplierPaths, SubprocessShell
from aiplatform.release.descriptor import DescriptorError, new_descriptor, parse_descriptor
from aiplatform.release.impact import SERVICES, assess, module_of
from aiplatform.release.passkeys import PinnedKey, write_pinned
from aiplatform.release.watcher import Watcher
from aiplatform.watchdog.records import RecordInbox
from tests.aiplatform.conftest import RecordingAudit
from tests.aiplatform.gate_fixtures import RP, World, build_world
from tests.aiplatform.virtual_authenticator import VirtualAuthenticator

REPO_SRC = Path(__file__).resolve().parents[2] / "src"

INSTALLER = """#!/bin/bash
# A stand-in for scripts/install/install.sh: records how it was called.
state="$(cd "$(dirname "$0")/../../.." && pwd)"
echo "$1 phases=$AIP_PHASES restart=$AIP_RESTART applier=$AIP_APPLIER" >> "$state/calls.txt"
[[ "$1" == --apply-release && -e "$state/fail" ]] && exit 1
exit 0
"""


class LocalShell(SubprocessShell):
    """Runs every command as the test's own account: the Owner and root are both us here."""

    def run(
        self,
        args: Sequence[str],
        *,
        user: str | None = None,
        env: Mapping[str, str] | None = None,
        log: Path | None = None,
    ) -> bytes:
        """Run `args` without switching account."""
        del user
        return super().run(args, env=env, log=log)


def git(repo: Path, *args: str) -> str:
    """Run git in `repo` and return its output."""
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True
    ).stdout.strip()


def commit_files(repo: Path, message: str, files: dict[str, str]) -> str:
    """Write `files` into `repo`, commit them, and return the commit id."""
    for name, text in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        if name.endswith(".sh"):
            path.chmod(0o755)
    git(repo, "add", "-A")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


@dataclass
class Bench:
    """A gate with an enrolled passkey, an Owner clone with two commits, and an applier."""

    world: World
    applier: Applier
    paths: ApplierPaths
    owner_repo: Path
    first: str
    second: str
    audit: RecordingAudit

    def approve(self, commit: str, device: VirtualAuthenticator | None = None) -> dict[str, str]:
        """Approve `commit` over the installed one, as Brain does with the Owner's passkey."""
        device = device or self.world.device
        options = self.world.gate.release_options(commit, self.installed())
        answer = device.get(options["public_key"])
        return dict(self.world.gate.approve_release(device.id, answer))

    def installed(self) -> str:
        """The installed commit."""
        return (self.paths.base / "current" / "COMMIT").read_text().strip()

    def status(self) -> dict[str, object]:
        """What Brain would show."""
        return dict(json.loads(self.paths.status.read_text()))

    def calls(self) -> list[str]:
        """How the installer was run."""
        path = self.paths.state / "calls.txt"
        return path.read_text().splitlines() if path.exists() else []


def pin(paths: ApplierPaths, *devices: VirtualAuthenticator) -> None:
    """Pin `devices`' public keys for installs, as `sudo aiapply pin-passkeys` does."""
    keys = [
        PinnedKey(
            d.id,
            d.key.public_key().public_bytes(
                serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
            ),
            -7,
            "Phone",
        )
        for d in devices
    ]
    write_pinned(paths.pinned, RP.rp_id, keys, 0)


@pytest.fixture
def bench(tmp_path: Path) -> Iterator[Bench]:
    """Everything a release install touches, in `tmp_path`."""
    world = build_world(tmp_path / "control")
    world.enroll_first_passkey()
    (tmp_path / "etc").mkdir()
    (tmp_path / "etc" / "gate-signing.pub").write_text(world.public_key + "\n")
    owner_repo = tmp_path / "owner" / "home-ai"
    owner_repo.mkdir(parents=True)
    git(owner_repo, "init", "-q", "-b", "main")
    first = commit_files(
        owner_repo,
        "first",
        {
            "scripts/install/install.sh": INSTALLER,
            "src/control_center/__init__.py": "",
            "src/control_center/__main__.py": "from control_center import app\n",
            "src/control_center/app.py": "VERSION = 1\n",
            "src/aiplatform/__init__.py": "",
            "src/aiplatform/watchdog/__init__.py": "",
            "src/aiplatform/watchdog/__main__.py": "",
        },
    )
    second = commit_files(owner_repo, "second", {"src/control_center/app.py": "VERSION = 2\n"})
    paths = ApplierPaths(
        inbox=tmp_path / "control" / "release",
        gate_key=tmp_path / "etc" / "gate-signing.pub",
        pinned=tmp_path / "etc" / "release-passkeys.json",
        state=tmp_path / "state",
        owner_repo=owner_repo,
        base=tmp_path / "opt",
        logs=tmp_path / "logs",
    )
    (paths.base / "current").mkdir(parents=True)
    (paths.base / "current" / "COMMIT").write_text(first + "\n")
    paths.state.mkdir()
    pin(paths, world.device)
    audit = RecordingAudit()
    applier = Applier(paths, LocalShell(), audit, clock=world.clock)
    yield Bench(world, applier, paths, owner_repo, first, second, audit)


# The descriptor -------------------------------------------------------------------------------


def test_descriptor_round_trips_and_refuses_short_ids() -> None:
    """The passkey signs a full commit id, never a short one that could become ambiguous."""
    descriptor = new_descriptor("a" * 40, "b" * 40, 100.0)
    assert parse_descriptor(json.loads(descriptor.canonical())) == descriptor
    with pytest.raises(DescriptorError):
        new_descriptor("abc123", "", 100.0)
    with pytest.raises(DescriptorError):
        parse_descriptor({**descriptor.to_json(), "extra": 1})


# The gate -------------------------------------------------------------------------------------


def test_gate_binds_the_passkey_to_the_release_and_signs_the_applier_record(bench: Bench) -> None:
    """The challenge is the descriptor's hash, and the record carries the assertion."""
    options = bench.world.gate.release_options(bench.second, bench.first)
    descriptor = parse_descriptor(options["descriptor"])
    assert options["public_key"]["challenge"] == descriptor.challenge()
    result = bench.world.gate.approve_release(
        bench.world.device.id, bench.world.device.get(options["public_key"])
    )
    assert result["commit"] == bench.second
    (path,) = bench.paths.inbox.glob("*.json")
    record = control_records.verify_record(
        json.loads(path.read_text()),
        bench.world.public_key,
        {"install_release"},
        0 + bench.world.clock(),
    )
    assert record.target == bench.second
    assert set(record.detail) == {"descriptor", "credential_id", "assertion"}
    watchdog = RecordInbox(
        bench.world.control_dir, bench.paths.gate_key, bench.paths.state / "w.json"
    )
    assert watchdog.take(bench.world.clock()) == ([], [])


def test_release_challenge_works_once_and_is_not_a_step_up(bench: Bench) -> None:
    """A release answer cannot be replayed, nor spent as an ordinary step-up, nor the reverse."""
    options = bench.world.gate.release_options(bench.second, bench.first)
    answer = bench.world.device.get(options["public_key"])
    with pytest.raises(GateError):
        bench.world.gate.verify_passkey(bench.world.device.id, answer)
    bench.world.gate.approve_release(bench.world.device.id, answer)
    with pytest.raises(GateError, match="already used"):
        bench.world.gate.approve_release(bench.world.device.id, answer)
    step_up = bench.world.device.get(bench.world.gate.step_up_options())
    with pytest.raises(GateError):
        bench.world.gate.approve_release(bench.world.device.id, step_up)


def test_only_brain_may_ask_for_a_release(bench: Bench) -> None:
    """The tool server's account cannot ask the gate to approve or start a release."""
    users = {1: "aitools", 2: "aiportal"}
    server = GateServer(bench.world.gate, lambda uid: users[uid])
    ask = {"op": "release_options", "commit": bench.second, "from_commit": bench.first}
    assert server.handle(1, ask) == {"ok": False, "error": "denied"}
    assert server.handle(2, ask)["ok"] is True
    assert server.handle(1, {"op": "approve_release"}) == {"ok": False, "error": "denied"}


# The applier ----------------------------------------------------------------------------------


def test_approved_release_is_installed_restarting_only_what_changed(bench: Bench) -> None:
    """Exit criterion: an approved release installs, restarts only Brain, and is audited."""
    bench.approve(bench.second)
    bench.applier.tick()
    status = bench.status()
    assert status["state"] == "installed", status
    assert status["services"] == ["Brain"]
    assert bench.calls() == ["--apply-release phases=4 restart=com.aiplatform.brain applier=1"]
    assert git(bench.paths.repo, "rev-parse", "HEAD") == bench.second
    results = [e["result"] for e in bench.audit.events if e["event"] == "release_install"]
    assert results == ["started", "installed"]


def test_failed_check_rolls_back(bench: Bench) -> None:
    """A failed step puts the previous release back and restarts the same services."""
    (bench.paths.state / "fail").touch()
    bench.approve(bench.second)
    bench.applier.tick()
    assert bench.status()["state"] == "rolled_back"
    assert [c.split()[0] for c in bench.calls()] == ["--apply-release", "--rollback"]
    assert "restart=com.aiplatform.brain" in bench.calls()[1]


def test_a_record_is_acted_on_once(bench: Bench) -> None:
    """A record copied back into the inbox is rejected, not installed twice."""
    bench.approve(bench.second)
    (record,) = bench.paths.inbox.glob("*.json")
    copy = record.read_text()
    bench.applier.tick()
    (bench.paths.inbox / "again.json").write_text(copy)
    bench.applier.tick()
    assert len(bench.calls()) == 1
    assert (bench.paths.inbox / "rejected" / "again.json").exists()


def test_unpinned_passkey_is_refused(bench: Bench) -> None:
    """A passkey the gate knows but the desk never pinned cannot install code."""
    other = VirtualAuthenticator(RP.rp_id, RP.origin, credential_id=b"added-later")
    options = bench.world.gate.registration_options()["public_key"]
    bench.world.gate.register_passkey(other.create(options), "Key", bench.world.brain())
    bench.approve(bench.second, other)
    bench.applier.tick()
    status = bench.status()
    assert status["state"] == "refused"
    assert "pin-passkeys" in str(status["message"])
    assert bench.calls() == []


def test_a_compromised_gate_cannot_swap_the_commit(bench: Bench) -> None:
    """The gate's key signs a record for another commit over a real approval: refused."""
    bench.approve(bench.second)
    (path,) = bench.paths.inbox.glob("*.json")
    real = json.loads(path.read_text())["record"]
    path.unlink()
    forged = control_records.sign_record(
        bench.world.secrets[SIGNING_KEY_NAME],
        "install_release",
        bench.first,
        bench.world.clock(),
        real["detail"],
    )
    control_records.write_record(bench.paths.inbox, forged)
    bench.applier.tick()
    assert bench.status()["state"] == "refused"
    assert bench.calls() == []


def test_a_compromised_gate_without_the_passkey_is_refused(bench: Bench) -> None:
    """A record whose assertion comes from a key the gate made up is refused."""
    rogue = VirtualAuthenticator(
        RP.rp_id, RP.origin, credential_id=bench.world.device.credential_id
    )
    descriptor = new_descriptor(bench.second, bench.first, bench.world.clock())
    assertion = rogue.get({"challenge": descriptor.challenge()})
    forged = control_records.sign_record(
        bench.world.secrets[SIGNING_KEY_NAME],
        "install_release",
        bench.second,
        bench.world.clock(),
        {"descriptor": descriptor.to_json(), "credential_id": rogue.id, "assertion": assertion},
    )
    bench.paths.inbox.mkdir(parents=True, exist_ok=True)
    control_records.write_record(bench.paths.inbox, forged)
    bench.applier.tick()
    assert bench.status()["state"] == "refused"
    assert "bad signature" in str(bench.status()["message"])


def test_tampered_record_never_reaches_the_installer(bench: Bench) -> None:
    """Changing any signed field breaks the gate's signature."""
    bench.approve(bench.second)
    (path,) = bench.paths.inbox.glob("*.json")
    signed = json.loads(path.read_text())
    signed["record"]["detail"]["descriptor"]["commit"] = bench.first
    path.write_text(json.dumps(signed))
    bench.applier.tick()
    assert (bench.paths.inbox / "rejected" / path.name).exists()
    assert bench.calls() == []


def test_approval_over_an_older_install_is_refused(bench: Bench) -> None:
    """If another release went in after the Owner approved, the approval no longer applies."""
    bench.approve(bench.second)
    (bench.paths.base / "current" / "COMMIT").write_text(bench.second + "\n")
    bench.applier.tick()
    assert "Tap Install again" in str(bench.status()["message"])


def test_shallow_clone_is_refused_until_the_watcher_completes_it(bench: Bench) -> None:
    """A shallow clone cannot make a complete bundle; the watcher fetches the rest."""
    origin = bench.owner_repo.parent / "origin.git"
    git(bench.owner_repo.parent, "clone", "-q", "--bare", str(bench.owner_repo), str(origin))
    shallow = bench.owner_repo.parent / "shallow"
    git(origin.parent, "clone", "-q", "--depth=1", f"file://{origin}", str(shallow))
    bench.applier.paths.owner_repo = shallow
    bench.approve(bench.second)
    bench.applier.tick()
    assert "missing older history" in str(bench.status()["message"])
    assert bench.calls() == []
    out = bench.owner_repo.parent / "available.json"
    Watcher(shallow, bench.paths.base, out, LocalShell(), clock=lambda: 5.0).check()
    assert git(shallow, "rev-parse", "--is-shallow-repository") == "false"
    bench.approve(bench.second)
    bench.applier.tick()
    assert bench.status()["state"] == "installed", bench.status()


def test_expired_approval_is_refused(bench: Bench) -> None:
    """The gate's record and the approval both last ten minutes."""
    bench.approve(bench.second)
    bench.world.clock.now += 11 * 60
    bench.applier.tick()
    assert bench.calls() == []
    assert any((bench.paths.inbox / "rejected").glob("*.json"))


def test_release_that_needs_the_desk_is_refused_with_the_command(bench: Bench) -> None:
    """A change to a launchd definition is never installed from Brain."""
    third = commit_files(bench.owner_repo, "third", {"launchd/com.aiplatform.brain.plist": "x"})
    bench.approve(third)
    bench.applier.tick()
    status = bench.status()
    assert status["state"] == "refused"
    assert "needs the desk" in str(status["message"])
    assert "scripts/install/install.sh" in str(status["message"])
    assert bench.calls() == []


# What a change affects ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("changed", "expected"),
    [
        (["src/control_center/app.py"], ["com.aiplatform.brain"]),
        (["src/control_center/web/src/App.tsx"], ["com.aiplatform.brain"]),
        (["docs/INFRASTRUCTURE.md", "tests/test_install_dry_run.py"], []),
        (["src/aiplatform/watchdog/records.py"], ["com.aiplatform.watchdog"]),
    ],
)
def test_impact_follows_the_imports(changed: list[str], expected: list[str]) -> None:
    """A service restarts only when a module it loads changed."""
    assert assess(REPO_SRC, changed).services == expected


def test_shared_modules_and_the_lockfile_reach_further() -> None:
    """The control records reach the watchdog, gate and applier; the lockfile reaches all."""
    services = assess(REPO_SRC, ["src/aiplatform/control_records.py"]).services
    assert {"com.aiplatform.watchdog", "com.aiplatform.approval-gate"} <= set(services)
    assert "com.aiplatform.config-applier" in services
    assert "com.aiplatform.egress-proxy" not in services
    assert len(assess(REPO_SRC, ["uv.lock"]).services) == len(SERVICES)


def test_desk_files_are_named() -> None:
    """policy.yaml, launchd definitions and the Phase 0 scripts need the desk."""
    impact = assess(REPO_SRC, ["config/policy.yaml", "launchd/x.plist", "README.md"])
    assert len(impact.desk_only) == 2
    assert module_of("src/aiplatform/ipc.py") == "aiplatform.ipc"
    assert module_of("src/aiplatform/release/__init__.py") == "aiplatform.release"


# The watcher ----------------------------------------------------------------------------------


def test_watcher_lists_merged_pull_requests_and_what_they_restart(tmp_path: Path) -> None:
    """Brain's "Update ready" shows each merged pull request by its title."""
    origin = tmp_path / "origin.git"
    work = tmp_path / "work"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    git(tmp_path, "clone", "-q", str(origin), str(work))
    first = commit_files(
        work,
        "first",
        {
            "src/control_center/__init__.py": "",
            "src/control_center/__main__.py": "from control_center import app\n",
            "src/control_center/app.py": "A = 1\n",
        },
    )
    git(work, "push", "-q", "origin", "HEAD:main")
    clone = tmp_path / "owner"
    git(tmp_path, "clone", "-q", str(origin), str(clone))
    git(work, "checkout", "-q", "-b", "feature")
    commit_files(work, "change", {"src/control_center/app.py": "A = 2\n"})
    git(work, "checkout", "-q", "main")
    git(
        work,
        "-c",
        "user.name=t",
        "-c",
        "user.email=t@t",
        "merge",
        "-q",
        "--no-ff",
        "feature",
        "-m",
        "Merge pull request #70 from danielnuon/feature\n\nShow updates in Brain",
    )
    git(work, "push", "-q", "origin", "main")
    base = tmp_path / "opt"
    (base / "current").mkdir(parents=True)
    (base / "current" / "COMMIT").write_text(first + "\n")
    out = tmp_path / "available.json"
    result = Watcher(clone, base, out, LocalShell(), clock=lambda: 5.0).check()
    assert result["error"] is None
    update = result["update"]
    assert update["behind"] == 2
    assert update["changes"][0]["title"] == "Show updates in Brain"
    assert update["changes"][0]["number"] == 70
    assert update["service_names"] == ["Brain"]
    assert json.loads(out.read_text()) == result


# The watcher and release tags (decision 228) ----------------------------------------------------


def _tagged_origin(tmp_path: Path) -> tuple[Path, Path, list[str]]:
    """An origin with four commits on main and a working clone; returns (work, origin, commits)."""
    origin = tmp_path / "origin.git"
    work = tmp_path / "work"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    git(tmp_path, "clone", "-q", str(origin), str(work))
    commits = [
        commit_files(
            work,
            f"Change {n} (#{n})",
            {"src/control_center/__init__.py": "", "src/control_center/app.py": f"A = {n}\n"},
        )
        for n in range(1, 5)
    ]
    git(work, "push", "-q", "origin", "HEAD:main")
    return work, origin, commits


def _tag(work: Path, name: str, commit: str, notes: str) -> None:
    git(
        work,
        "-c",
        "user.name=t",
        "-c",
        "user.email=t@t",
        "tag",
        "-a",
        "--cleanup=verbatim",  # as scripts/release/cut.py tags, so "### " headings survive
        name,
        "-m",
        "T",
        "-m",
        notes,
        commit,
    )
    git(work, "push", "-q", "origin", f"refs/tags/{name}")


def _check(tmp_path: Path, origin: Path, installed: str) -> dict:
    clone = tmp_path / "owner"
    if not clone.exists():
        git(tmp_path, "clone", "-q", "--no-tags", str(origin), str(clone))
    base = tmp_path / "opt"
    (base / "current").mkdir(parents=True, exist_ok=True)
    (base / "current" / "COMMIT").write_text(installed + "\n")
    return Watcher(
        clone, base, tmp_path / "available.json", LocalShell(), clock=lambda: 5.0
    ).check()


def test_watcher_offers_the_newest_release_not_the_head_of_main(tmp_path: Path) -> None:
    """A commit on main after the newest tag has not passed CI yet, so it is not offered."""
    work, origin, c = _tagged_origin(tmp_path)
    _tag(work, "v2026.12.1", c[0], "### New\n- One (#1)")
    _tag(work, "v2026.12.2", c[2], "### Fixes\n- Three (#3)")
    result = _check(tmp_path, origin, c[0])
    assert result["installed_version"] == "2026.12.1"
    update = result["update"]
    assert update["commit"] == c[2]
    assert update["version"] == "2026.12.2"
    assert [v["version"] for v in update["versions"]] == ["2026.12.2"]
    assert update["versions"][0]["notes"] == "### Fixes\n- Three (#3)"
    assert [ch["number"] for ch in update["changes"]] == [3, 2]
    assert update["changes"][0]["title"] == "Change 3"


def test_watcher_lists_every_version_since_the_installed_one(tmp_path: Path) -> None:
    """Versions are sorted by number, not by text: 2026.12.10 is newer than 2026.12.9."""
    work, origin, c = _tagged_origin(tmp_path)
    _tag(work, "v2026.12.9", c[1], "nine")
    _tag(work, "v2026.12.10", c[3], "ten")
    update = _check(tmp_path, origin, c[0])["update"]
    assert update["version"] == "2026.12.10"
    assert [v["version"] for v in update["versions"]] == ["2026.12.10", "2026.12.9"]


def test_watcher_never_offers_a_release_behind_the_installed_commit(tmp_path: Path) -> None:
    """An install made before tags existed can be ahead of the newest tag: nothing to offer."""
    work, origin, c = _tagged_origin(tmp_path)
    _tag(work, "v2026.12.1", c[1], "one")
    result = _check(tmp_path, origin, c[3])
    assert result["update"] is None
    assert result["installed_version"] is None


def test_watcher_falls_back_to_main_without_release_tags(tmp_path: Path) -> None:
    """Before the first release tag, the head of main is offered as before, with no version."""
    work, origin, c = _tagged_origin(tmp_path)
    git(work, "tag", "not-a-release", c[3])
    git(work, "push", "-q", "origin", "refs/tags/not-a-release")
    update = _check(tmp_path, origin, c[0])["update"]
    assert update["commit"] == c[3]
    assert update["version"] is None
    assert update["versions"] == []


def test_watcher_is_up_to_date_on_the_newest_release(tmp_path: Path) -> None:
    """Installed on the newest tag: no update, and the installed version is named."""
    work, origin, c = _tagged_origin(tmp_path)
    _tag(work, "v2026.12.1", c[2], "one")
    result = _check(tmp_path, origin, c[2])
    assert result["update"] is None
    assert result["installed_version"] == "2026.12.1"
