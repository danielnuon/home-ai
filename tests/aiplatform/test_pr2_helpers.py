"""Tests for the coder's helpers: the checks script, the coach's notes and what a retry is told."""

import importlib
import json
import re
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
shim = importlib.import_module("shim")
spec_size = importlib.import_module("spec_size")
trim = importlib.import_module("trim")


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
    ("heads", "review", "job", "checks", "helped", "ruled"),
    [
        (1, "", "code", ["true"], True, True),
        (0, "", "code", ["true"], True, False),
        (1, "m", "code", ["true"], False, False),
        (1, "", "plan", ["true"], True, False),
        (0, "", "code", [], False, False),
    ],
)
def test_every_coding_run_gets_the_helpers_and_half_the_rules(
    run_mod: Any,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    heads: int,
    review: str,
    job: str,
    checks: list[str],
    helped: bool,
    ruled: bool,
) -> None:
    """The script is there before the agent starts; a review gets none of it."""
    monkeypatch.setattr(run_mod.secrets, "randbelow", lambda _n: heads)
    agent = FakeAgent()
    args = Namespace(review_model=review, lead=None, base_sha="b")
    run_mod.run_and_tidy(agent, "spec", {"checks": checks, "job": job}, args)
    switches = {"helped": helped, "led": False, "originals": False, "ruled": ruled}
    script = run_mod.install_command(run_mod.checks_script(checks, []))
    assert agent.did == ([script] if helped else []) + [("spec", switches)]
    assert (agent.coach is not None) is helped
    assert agent.ruled is ruled


@pytest.mark.parametrize(("printed", "told"), [("kept\n", True), ("", False)])
def test_the_agent_is_told_of_its_files_only_when_there_are_any(
    run_mod: Any,  # noqa: F811
    printed: str,
    told: bool,
) -> None:
    """A task that only makes new files has nothing to undo."""
    agent = FakeAgent()
    agent.env.execute = lambda action: agent.did.append(action["command"]) or {"output": printed}
    args = Namespace(review_model="", lead=None, base_sha="b")
    run_mod.run_and_tidy(agent, "spec", {"allowed_paths": ["src/a.py"]}, args)
    assert agent.did[0] == lead.keep_originals(["src/a.py"])
    assert agent.did[1][1]["originals"] is told


def test_the_prompt_asks_for_no_switch_the_run_forgets(run_mod: Any) -> None:  # noqa: F811
    """The template is strict: a name nobody passes would stop every run."""
    text = (_HERE / "agent.yaml").read_text().split("instance_template: |")[1]
    text = text.split("\nmodel:")[0]
    agent = FakeAgent()
    args = Namespace(review_model="", lead=None, base_sha="b")
    run_mod.run_and_tidy(agent, "spec", {}, args)
    assert set(re.findall(r"\{%-? if (\w+)", text)) == set(agent.did[0][1])
    assert text.count("{%- if ") == text.count("{%- endif ") == 4


def test_the_files_are_copied_as_they_were(tmp_path: Path) -> None:
    """Under the same paths, without folders and files that do not exist yet."""
    work, kept = tmp_path / "work", tmp_path / "kept"
    (work / "src").mkdir(parents=True)
    (work / "src" / "a b.py").write_text("old\n")
    command = lead.keep_originals(["src/a b.py", "src/new.py", "src"])
    command = command.replace("/work", str(work)).replace(lead.ORIGINALS, str(kept))
    done = subprocess.run(["sh", "-c", command], capture_output=True, text=True, check=True)
    assert done.stdout == "kept\n"
    assert [p.name for p in kept.rglob("*") if p.is_file()] == ["a b.py"]
    assert (kept / "src" / "a b.py").read_text() == "old\n"
    assert lead.keep_originals([]) == ""


BOTH = ["src/a.py", "tests/test_a.py"]


@pytest.mark.parametrize(
    ("body", "allowed", "large"),
    [
        ("x" * 2201, BOTH, True),
        ("x" * 2200, BOTH, False),
        ("x" * 2201, ["scripts/a.py", "tests/test_a.py"], True),
        ("x" * 2201, ["src/a.py"], False),
        ("x" * 2201, ["tests/test_a.py"], False),
        ("x" * 2201, [], False),
        ("x" * 2201 + "\ncat <<'EOF' > src/a.py\n", BOTH, False),
    ],
)
def test_a_long_spec_for_code_and_tests_is_large(
    body: str, allowed: list[str], large: bool
) -> None:
    """The front matter does not count, and an edit that is ready to run is no work."""
    front = "---\nid: a\nnote: " + "y" * 3000 + "\n---\n"
    assert spec_size.is_large(front + body, allowed) is large


@pytest.mark.parametrize(
    ("front", "size", "room"),
    [
        ("steps: 60\nminutes: 40", 2201, (90, 60)),
        ("steps: 60\nminutes: 40", 100, (60, 40)),
        ("steps: 60\nminutes: 40\njob: plan", 2201, (60, 40)),
        ("steps: 190\nminutes: 80", 2201, (tq.MAX_RETRY_STEPS, tq.MAX_RETRY_MINUTES)),
        ("steps: 210\nminutes: 100", 2201, (210, 100)),
    ],
)
@pytest.mark.parametrize("way", ["inbox", "work item"])
def test_a_large_task_is_queued_with_more_room(
    tmp_path: Path, way: str, front: str, size: int, room: tuple[int, int]
) -> None:
    """In its record, so claiming and draining plan with the time it may really take."""
    listed = f"allowed_paths: [{', '.join(BOTH)}]"
    spec = f"---\nid: t1\n{listed}\n{front}\n---\nCreate a.py.\n" + "x" * size
    if way == "inbox":
        q = queue_with(tmp_path, t1=spec)
    else:
        q = queue_with(tmp_path)
        q.add_work("item", "t1", spec)
    task = q.load("t1")
    assert (task["steps"], task["minutes"]) == room
    assert tq.attempt_limits(task) == room


def test_a_large_task_gets_still_more_after_a_step_limit() -> None:
    """The retry's factor counts from the raised numbers, up to the caps."""
    task = {"steps": 90, "minutes": 60, "history": [{"exit_status": "LimitsExceeded"}]}
    assert tq.attempt_limits(task) == (135, tq.MAX_RETRY_MINUTES)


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
def test_the_metrics_say_which_half_a_run_was_in(
    tmp_path: Path, value: Any, kept: bool | None
) -> None:
    """Without this the two halves could not be told apart."""
    q = queue_with(tmp_path, t1=SPEC)
    task = q.load("t1")
    q.finish(task, {"ok": False, "note": "x", "quick": value})
    line = json.loads((q.root / "metrics.jsonl").read_text())
    assert (line["quick"], line["ruled"]) == (kept, None)


def talk(
    steps: int, command: str = "c" * 3000, output: str = "o" * 3000, prose: str = ""
) -> list[dict[str, Any]]:
    """A conversation of this many steps, about 6,000 characters each."""
    messages = [{"role": "system", "content": "S" * 900}, {"role": "user", "content": "T" * 900}]
    for number in range(steps):
        call = {"id": f"{number}", "type": "function"}
        call["function"] = {"name": "bash", "arguments": json.dumps({"command": command})}
        messages.append(
            {"role": "assistant", "content": f"step {number}{prose}", "tool_calls": [call]}
        )
        messages.append({"role": "tool", "tool_call_id": f"{number}", "content": output})
    return messages


def test_a_prompt_that_fits_is_sent_whole() -> None:
    """Most runs never notice."""
    messages = talk(19)
    assert trim.size(messages) < trim.HIGH_CHARS
    assert trim.Trimmer().fit(messages) == messages


def test_a_long_prompt_loses_its_oldest_steps_text() -> None:
    """The task, the newest steps and what each step was about stay."""
    messages = talk(25)
    before = json.dumps(messages)
    sent = trim.Trimmer().fit(messages)
    assert trim.LOW_CHARS * 0.9 < trim.size(sent) <= trim.LOW_CHARS
    assert len(sent) == len(messages)
    assert (sent[:2], sent[-10:]) == (messages[:2], messages[-10:])
    assert sent[3] == messages[3] | {"content": trim.GONE_OUTPUT}
    assert sent[2]["content"] == "step 0"
    command = json.loads(sent[2]["tool_calls"][0]["function"]["arguments"])["command"]
    assert command == "c" * 200 + trim.GONE_COMMAND
    assert sent[2]["tool_calls"][0]["id"] == "0"
    assert json.dumps(messages) == before


def test_the_border_stays_put_between_calls() -> None:
    """The start of the prompt must not change at every step, or the cache is useless."""
    trimmer = trim.Trimmer()
    first = trimmer.fit(talk(25))
    later = trimmer.fit(talk(28))
    assert later[: len(first)] == first


def test_huge_newest_steps_still_fit() -> None:
    """When five steps alone are too long, all but the last one may be shortened."""
    sent = trim.Trimmer().fit(talk(6, command="c" * 26_000))
    assert trim.size(sent) <= trim.HIGH_CHARS
    assert sent[-2:] == talk(6, command="c" * 26_000)[-2:]


def test_short_and_odd_messages_stay() -> None:
    """Nothing is gained by cutting short text, and an unreadable call is not ours to change."""
    odd = {"function": {"name": "bash", "arguments": "{broken" + "x" * 900}}
    for message in (
        {"role": "tool", "content": "o" * trim.SHORT},
        {"role": "assistant", "tool_calls": [odd]},
        {"role": "user", "content": "f" * 900},
    ):
        assert trim._shorter(message) == message


def test_the_run_sends_a_trimmed_conversation() -> None:
    """``run.py`` uses the trimming model, and trims what is sent, not what is saved."""
    text = (_HERE / "run.py").read_text()
    assert text.count("model = TrimmedModel(") == 1
    assert "return self._trimmer.fit(super()._prepare_messages_for_api(messages))" in text


def test_a_very_long_run_still_fits() -> None:
    """Shortened steps add up too, so the oldest go; the cuts must stay rare for the cache."""
    trimmer, cuts = trim.Trimmer(), set()
    for steps in range(1, 201):
        messages = talk(steps, "c" * 390, "o" * 1500, "p" * 600)
        sent = trimmer.fit(messages)
        assert trim.size(sent) <= trim.HIGH_CHARS
        assert sent[:2] == messages[:2]
        assert sent[2]["role"] == "assistant"
        assert sent[-10:] == messages[-10:]
        cuts.add((trimmer._first, trimmer._border))
    assert trimmer._first > trim.HEAD
    assert len(cuts) < 12


def test_older_words_are_shortened_too() -> None:
    """The start of a step's reasoning says what it was about."""
    old = trim._shorter({"role": "assistant", "content": "p" * 900})
    assert old["content"] == "p" * 200 + " [...]"


def test_a_big_file_is_never_read(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Its size is asked first."""
    asked: list[tuple[str, ...]] = []
    real = lead._git
    monkeypatch.setattr(lead, "MAX_BYTES", 5)
    monkeypatch.setattr(lead, "_git", lambda where, *a: asked.append(a) or real(where, *a))
    assert not lead.keep(repo, ["sub/a b.py"], tmp_path / "t.tar")
    assert [a[:2] for a in asked if a[0] == "cat-file"] == [("cat-file", "-s")]


@pytest.mark.parametrize(("data_class", "quoted"), [("public", True), ("restricted", False)])
def test_a_restricted_retry_gets_no_output(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, data_class: str, quoted: bool
) -> None:
    """Its output is kept nowhere, so it may not reach the history either."""
    log = tmp_path / "log"
    log.write_text("$ docker start -a c1\na private line\n")
    done = {"exit_status": "Submitted", "files_touched": ["a"], "task_dir": str(tmp_path)}
    monkeypatch.setattr(tq, "sh", lambda *_, **__: 0)
    monkeypatch.setattr(tq, "_preflight_or_fail", lambda *_: None)
    monkeypatch.setattr(tq, "run_agent", lambda *_: (done, ""))
    monkeypatch.setattr(tq, "verify", lambda *_: (False, "check failed: a (exit 1)"))
    with pytest.raises(tq.AttemptFailed) as caught:
        tq._run_code_path({"id": "t", "data_class": data_class}, "abc", None, log, {})
    assert "check failed: a (exit 1)" in caught.value.feedback
    assert ("a private line" in caught.value.feedback) is quoted


@pytest.mark.parametrize(
    ("review", "job", "server", "worker", "thrown"),
    [
        ("", "code", False, True, True),
        ("", None, False, True, True),
        ("m", "code", False, True, False),
        ("", "plan", False, True, False),
        ("", "code", True, True, False),
        ("", "code", False, False, False),
    ],
)
def test_the_length_coin_is_thrown_only_where_it_counts(
    run_mod: Any,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    review: str,
    job: str | None,
    server: bool,
    worker: bool,
    thrown: bool,
) -> None:
    """A run whose thinking nobody shortens belongs to neither half."""
    monkeypatch.setattr(run_mod, "server_up", lambda: server)
    monkeypatch.setattr(run_mod, "worker_up", lambda: worker)
    meta = {"job": job} if job else {}
    for side in (0, 1):
        monkeypatch.setattr(run_mod.secrets, "randbelow", lambda _n, side=side: side)
        got = run_mod.quick_coin(Namespace(review_model=review), meta)
        assert got is (bool(side) if thrown else None)


@pytest.mark.parametrize("quick", [True, False])
def test_the_coin_reaches_the_shim(
    run_mod: Any,  # noqa: F811
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    quick: bool,
) -> None:
    """A switch lost on the way would make both halves the same and the comparison worthless."""
    seen: list[list[str]] = []

    def start(cmd: list[str], **_k: Any) -> Any:
        seen.append(cmd)
        return SimpleNamespace(poll=lambda: 1, terminate=lambda: None)

    token = tmp_path / "token"
    token.write_text("t")
    monkeypatch.setattr(shim, "WORKER_TOKEN", token)
    monkeypatch.setattr(shim.subprocess, "Popen", start)
    monkeypatch.setattr(run_mod, "server_up", lambda: False)
    monkeypatch.setattr(run_mod, "worker_up", lambda: True)
    monkeypatch.setattr(run_mod, "start_shim", shim.start_shim)
    with pytest.raises(SystemExit):
        run_mod.start_server(tmp_path / "log", quick=quick)
    assert ("--quick" in seen[0]) is quick
