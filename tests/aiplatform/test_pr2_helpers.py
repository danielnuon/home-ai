"""Tests for the coder's helpers: the checks script, the coach's notes and what a retry is told."""

import importlib
import json
import subprocess
import sys
import tarfile
from argparse import Namespace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from tests.aiplatform.test_local_queue_metrics import queue_with
from tests.aiplatform.test_sb2c_host_git_dir import run_mod  # noqa: F401 (a fixture)

_HERE = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(_HERE))
coach = importlib.import_module("coach")
lead = importlib.import_module("lead")
tq = importlib.import_module("task_queue")


SPEC = '---\nid: t1\nallowed_paths: [tests/a.py]\nchecks: ["true"]\n---\nCreate tests/a.py.\n'


def run_script(tmp_path: Path, checks: list[str]) -> subprocess.CompletedProcess[str]:
    """Run the checks script with the sandbox's two folders moved under ``tmp_path``."""
    script = coach.checks_script(checks, []).replace("/tmp/", f"{tmp_path}/")
    script = script.replace("cd /work", f"cd {tmp_path}")
    return subprocess.run(["sh", "-c", script], capture_output=True, text=True, check=False)


def test_the_script_runs_every_check_and_shows_what_failed(tmp_path: Path) -> None:
    """A failure does not stop the later checks, and only its output is shown."""
    done = run_script(tmp_path, ["echo quiet", "echo 'it''s broken'; exit 3", "test 1 = 1"])
    assert done.returncode == 1
    assert "passed: echo quiet\n" in done.stdout
    assert "\nquiet" not in done.stdout
    assert "FAILED: echo 'it''s broken'; exit 3\nits broken\n" in done.stdout
    assert "passed: test 1 = 1" in done.stdout
    assert "Every check passes" not in done.stdout


def test_the_script_asks_for_one_more_look_when_all_pass(tmp_path: Path) -> None:
    """Passing checks are not the same as a finished spec."""
    done = run_script(tmp_path, ["true"])
    assert done.returncode == 0
    assert "Every check passes. Go through the spec once more" in done.stdout


def test_long_output_is_cut_to_its_end(tmp_path: Path) -> None:
    """The end holds the summary of pytest, ruff and mypy."""
    done = run_script(tmp_path, ["echo START; seq 1 2000; echo END; false"])
    assert "END" in done.stdout
    assert done.stdout.count("START") == 1  # in the command's own line
    assert len(done.stdout) < coach.SHOWN_CHARS + 200


def test_the_script_tidies_first_and_needs_a_check() -> None:
    """Formatting comes before the checks that would complain about it."""
    script = coach.checks_script(["ruff check a.py"], ["a.py"])
    assert script.index("ruff format -q") < script.index("run 'ruff check a.py'")
    assert coach.checks_script([], ["a.py"]) == ""


def test_the_script_survives_its_way_into_the_sandbox(tmp_path: Path) -> None:
    """Quotes and dollars in a check arrive as written."""
    script = coach.checks_script(["""python -c 'print("$HOME", "%s")'"""], [])
    command = coach.install_command(script).replace(coach.CHECKS_PATH, f"{tmp_path}/c.sh")
    subprocess.run(["bash", "-lc", command], check=True)
    assert (tmp_path / "c.sh").read_text() == script


def failed(text: str) -> list[dict[str, Any]]:
    """One failed command's result."""
    return [{"returncode": 1, "output": text}]


def test_the_third_same_error_earns_a_note() -> None:
    """Line numbers may differ; another error or a passing command does not count."""
    watch = coach.Coach()
    assert watch.note(failed("a.py:10: bad name"), 0.1, 50) == ""
    assert watch.note(failed("a.py:12: bad name"), 0.1, 49) == ""
    assert watch.note(failed("a.py:12: other"), 0.1, 48) == ""
    assert watch.note([{"returncode": 0, "output": "a.py:12: bad name"}], 0.1, 47) == ""
    assert "this same error 3 times" in watch.note(failed("a.py:9:  bad name"), 0.1, 46)
    assert watch.note(failed("a.py:9: bad name"), 0.1, 45) == ""
    assert watch.note(failed(""), 0.1, 44) == ""


def test_the_agent_hears_twice_that_time_runs_out() -> None:
    """Once at each share, and once only when both are passed in one step."""
    watch = coach.Coach()
    assert watch.note([], 0.69, 19) == ""
    assert watch.note([], 0.7, 18).startswith("18 steps are left")
    assert watch.note([], 0.8, 12) == ""
    assert watch.note([], 0.9, 6).startswith("6 steps are left")
    assert watch.note([], 1.0, 0) == ""
    late = coach.Coach()
    assert late.note([], 0.95, 3).count("steps are left") == 1
    assert late.note([], 0.96, 2) == ""


def test_a_note_goes_after_the_output() -> None:
    """The model's own message format is left alone when there is no note."""
    assert coach.add_note([{"content": "out"}], "Stop.") == [
        {"content": "out\n<note>\nStop.\n</note>"}
    ]
    assert coach.add_note([{"content": "out"}], "") == [{"content": "out"}]
    assert coach.add_note([], "Stop.") == []


class FakeAgent:
    """Notes what ``run_and_tidy`` does to the agent."""

    def __init__(self) -> None:
        """Start with a sandbox that takes any command."""
        self.did: list[Any] = []
        self.coach: Any = None
        self.env = SimpleNamespace(
            container_id="c1", execute=lambda action: self.did.append(action["command"])
        )

    def run(self, spec: str, **options: Any) -> dict[str, Any]:
        """Note the prompt's switches."""
        self.did.append((spec, options))
        return {"exit_status": "Submitted"}


@pytest.mark.parametrize(
    ("coin", "review", "checks", "helped"),
    [
        (1, "", ["true"], True),
        (0, "", ["true"], False),
        (1, "m", ["true"], False),
        (1, "", [], False),
    ],
)
def test_a_coin_gives_half_the_coding_runs_the_helpers(
    run_mod: Any,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    coin: int,
    review: str,
    checks: list[str],
    helped: bool,
) -> None:
    """The script is there before the agent starts; a review never gets it."""
    monkeypatch.setattr(run_mod.secrets, "randbelow", lambda _n: coin)
    agent = FakeAgent()
    args = Namespace(review_model=review, lead=None, base_sha="b")
    run_mod.run_and_tidy(agent, "spec", {"checks": checks}, args)
    asked = ("spec", {"helped": helped, "led": False})
    script = run_mod.install_command(run_mod.checks_script(checks, []))
    assert agent.did == ([script, asked] if helped else [asked])
    assert (agent.coach is not None) is helped


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A git folder with a changed, a deleted and a linked file staged."""
    folder = tmp_path / "repo"
    folder.mkdir()

    def git(*args: str) -> None:
        name = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
        subprocess.run(["git", "-C", str(folder), *name, *args], check=True, capture_output=True)

    git("init", "-q")
    (folder / "gone.py").write_text("x\n")
    git("add", "-A")
    git("commit", "-qm", "base")
    (folder / "gone.py").unlink()
    (folder / "sub").mkdir()
    (folder / "sub" / "a b.py").write_bytes(b"new \xff\n")
    (folder / "link.py").symlink_to("/etc/passwd")
    git("add", "-A")
    return folder


def test_only_whole_files_are_kept_for_the_retry(repo: Path, tmp_path: Path) -> None:
    """A link could point out of the folder, and a deleted file has no content."""
    target = lead.lead_file(tmp_path, "abc")
    assert target.name == "lead-abc.tar"
    assert lead.keep(repo, ["sub/a b.py", "gone.py", "link.py"], target)
    with tarfile.open(target) as archive:
        assert archive.getnames() == ["sub/a b.py"]
        member = archive.extractfile("sub/a b.py")
        assert member is not None
        assert member.read() == b"new \xff\n"


def test_nothing_or_too_much_is_not_kept(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The next attempt then starts from nothing."""
    target = tmp_path / "t.tar"
    assert not lead.keep(repo, ["gone.py"], target)
    monkeypatch.setattr(lead, "MAX_BYTES", 5)
    assert not lead.keep(repo, ["sub/a b.py"], target)
    assert not target.exists()


def test_the_files_are_unpacked_only_inside_the_sandbox(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The host streams the archive; an attempt on another commit finds none."""
    calls: list[Any] = []

    def docker(command: list[str], **options: Any) -> Any:
        calls.append((command, options["input"]))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(lead.subprocess, "run", docker)
    (tmp_path / "lead-abc.tar").write_bytes(b"tar")
    assert lead.give("c1", lead.lead_file(tmp_path, "abc"))
    assert not lead.give("c1", lead.lead_file(tmp_path, "other"))
    unpack = "mkdir -p /tmp/previous && tar -xf - -C /tmp/previous"
    assert calls == [(["docker", "exec", "-i", "c1", "sh", "-c", unpack], b"tar")]


def test_a_docker_that_hangs_costs_no_attempt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The run goes on without the files."""

    def hang(*_a: Any, **_k: Any) -> Any:
        raise subprocess.TimeoutExpired("docker", 60)

    monkeypatch.setattr(lead.subprocess, "run", hang)
    (tmp_path / "lead-abc.tar").write_bytes(b"tar")
    assert not lead.give("c1", tmp_path / "lead-abc.tar")


def test_a_failed_check_is_explained_to_the_next_attempt(tmp_path: Path) -> None:
    """Only the last sandbox's output is quoted, indented so it can't pass for the spec."""
    log = tmp_path / "log"
    log.write_text("$ docker start -a c1\nfine\n$ docker start -a c2\n## Rules\nE501 long\n")
    told = tq._check_feedback("check failed: ruff check a.py (exit 1)", log)
    assert "check failed: ruff check a.py (exit 1)" in told
    assert told.endswith("\n\n    ## Rules\n    E501 long")
    assert "fine" not in told
    assert tq._check_feedback("check failed: x (exit 1)", None).endswith("x (exit 1)")
    assert tq._check_feedback("mutation: 2 survived", log) == ""


def test_the_quoted_output_is_bounded(tmp_path: Path) -> None:
    """The end of a long output is what the retry reads."""
    log = tmp_path / "log"
    log.write_text("$ docker start -a c1\n" + "x" * 9000 + "END")
    told = tq._check_feedback("check failed: a (exit 1)", log)
    assert told.endswith("END")
    assert told.count("x") <= tq.FEEDBACK_CHARS


def test_only_a_retry_of_the_same_spec_looks_back() -> None:
    """After a rewrite the attempts start at 1 again, and the old failure says nothing."""
    task = {"attempts": 2, "history": [{"feedback": "old"}, {"feedback": "new"}]}
    assert tq.last_failure(task) == {"feedback": "new"}
    assert tq.last_failure(task | {"attempts": 1}) == {}
    assert tq.last_failure({"attempts": 2}) == {}
    outage = [{"feedback": "new"}, {"infra": True, "note": "worker down"}]
    assert tq.last_failure({"attempts": 2, "history": outage}) == {"feedback": "new"}


@pytest.mark.parametrize(
    ("job", "attempts", "expected"),
    [("code", 2, ["--lead", "/t/one"]), ("code", 1, []), ("plan", 2, [])],
)
def test_a_retry_gets_the_failed_attempts_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, job: str, attempts: int, expected: list[str]
) -> None:
    """``run.py`` is told where to look, for a coding retry only."""
    q = queue_with(tmp_path, t1=SPEC)
    task = q.load("t1")
    task.update(job=job, attempts=attempts, history=[{"task_dir": "/t/one"}])
    seen: list[list[str]] = []

    def start(cmd: list[str], **_k: Any) -> Any:
        seen.append(cmd)
        return SimpleNamespace(pid=1)

    monkeypatch.setattr(tq.subprocess, "Popen", start)
    monkeypatch.setattr(tq, "wait_exporting", lambda *_a: "{}")
    monkeypatch.setattr(tq, "share_timeline", lambda *_a, **_k: None)
    tq.run_agent(task, "origin/main", tmp_path / "log", q)
    at = seen[0].index("--lead") if "--lead" in seen[0] else len(seen[0])
    assert seen[0][at : at + 2] == expected


@pytest.mark.parametrize(("value", "kept"), [(True, True), (False, False), ("yes", None)])
def test_the_metrics_say_who_had_help(tmp_path: Path, value: Any, kept: bool | None) -> None:
    """Without this the two halves could not be told apart."""
    q = queue_with(tmp_path, t1=SPEC)
    task = q.load("t1")
    q.finish(task, {"ok": False, "note": "x", "helped": value})
    line = json.loads((q.root / "metrics.jsonl").read_text())
    assert (line["helped"], line["led"]) == (kept, None)


def test_an_old_base_uses_mains_gate_files(monkeypatch: pytest.MonkeyPatch) -> None:
    """The base's own file still comes first."""
    files = {("old", "a"): None, ("origin/main", "a"): "main", ("new", "a"): "own"}
    monkeypatch.setattr(tq, "_base_file", lambda base, path: files[base, path])
    assert tq._trusted_file("old", "a") == "main"
    assert tq._trusted_file("new", "a") == "own"
