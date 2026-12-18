"""Job timelines for Brain's Jobs page (decision 257): the runner's lines and the queue's export."""

import importlib.util
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

_DIR = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(_DIR))


def _load(name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, _DIR / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


tl = _load("timeline")
rx = _load("run_export")

# A made-up key in the shape the scrubber looks for, never a real one.
PLANTED = "AKIA" + "Z" * 16
TASK = {"id": "wd1-item-page", "data_class": "public"}


def write_lines(path: Path, *lines: dict[str, Any]) -> None:
    """Append lines to a timeline file."""
    with path.open("a") as out:
        for line in lines:
            out.write(json.dumps(line) + "\n")


def test_step_line_caps_reason_command_and_keeps_head_and_tail_of_output() -> None:
    """Reason 1,000, command 500, excerpt 2,000 as head plus tail; never the prompt."""
    output = "HEAD" + "x" * 10_000 + "TAIL"
    line = tl.step_line(
        3,
        "r" * 5000,
        [{"command": "c" * 900}],
        [{"output": output, "returncode": 1}],
        excerpts=True,
    )
    assert line["step"] == 3
    assert len(line["reason"]) == tl.REASON_CAP
    command = line["commands"][0]
    assert len(command["command"]) == tl.COMMAND_CAP
    assert command["exit"] == 1
    assert len(command["excerpt"]) == tl.EXCERPT_CAP
    assert command["excerpt"].startswith("HEAD") and command["excerpt"].endswith("TAIL")
    assert line["approvals"] == []
    assert set(line) == {"step", "time", "reason", "commands", "approvals"}


def test_restricted_runs_keep_no_excerpt_and_missing_outputs_are_empty() -> None:
    """With excerpts off no output text is kept; a command that never ran has no exit."""
    line = tl.step_line(
        1, "why", [{"command": "a"}, {"command": "b"}], [{"output": "secret"}], excerpts=False
    )
    assert [c["excerpt"] for c in line["commands"]] == [None, None]
    assert line["commands"][1]["exit"] is None
    assert "secret" not in json.dumps(line)


def test_stated_reason_falls_back_to_the_end_of_the_thinking() -> None:
    """A tool call with no text still gets a reason: the last part of the model's reasoning."""
    assert tl.stated_reason({"content": " Run the tests. "}) == "Run the tests."
    assert tl.stated_reason({"content": "", "reasoning_content": "check the stub"}) == (
        "check the stub"
    )
    long = "a" * 3000 + " so I will run pytest"
    reason = tl.stated_reason({"content": None, "reasoning_content": long})
    assert len(reason) == tl.REASON_CAP and reason.endswith("so I will run pytest")
    assert reason.startswith("…")
    assert tl.stated_reason({"content": None}) == ""


def test_numstat_gives_line_counts_and_binary_files() -> None:
    """Files changed come from git diff --numstat; binary files have no counts."""
    files = tl.numstat_files("3\t1\tsrc/a.py\n-\t-\timg.png\nnot a line\n")
    assert files == [
        {"path": "src/a.py", "added": 3, "removed": 1},
        {"path": "img.png", "added": None, "removed": None},
    ]


def test_read_skips_junk_and_a_cut_first_line(tmp_path: Path) -> None:
    """Only whole JSON objects come back."""
    path = tmp_path / "t.jsonl"
    path.write_text('{"step": 1}\nnot json\n[1]\n{"step": 2}\n')
    assert tl.read(path) == [{"step": 1}, {"step": 2}]
    assert tl.read(tmp_path / "missing.jsonl") == []


def test_scrub_redacts_a_planted_secret_in_an_excerpt() -> None:
    """A match becomes [redacted <kind>]; the rest of the text stays."""
    text = f"export KEY={PLANTED}\nok"
    out = rx.scrub(text, 2000)
    assert PLANTED not in out
    assert "[redacted" in out
    assert out.endswith("ok")


def test_scrub_leaks_no_part_of_a_key_hidden_with_invisible_or_compatibility_characters() -> None:
    """A zero-width space or a compatibility character before the key cannot shift the redaction."""
    for text in ["x AKIA\u200b" + "Z" * 16 + " tail", "\u2474AKIA" + "Z" * 16 + " tail"]:
        out = rx.scrub(text, 2000)
        assert "Z" not in out and "AK" not in out, out
        assert out.endswith(" tail") and "[redacted aws_key]" in out


def test_scrub_drops_a_field_the_rescan_still_flags(monkeypatch: Any) -> None:
    """When a redaction leaves something the scrubber still matches, the whole field goes."""
    calls = iter([1, 2])

    class Finding:
        kind, start, end = "aws_key", 0, 1

    class Result:
        def __init__(self) -> None:
            self.findings = (Finding(),) if next(calls) else ()

    monkeypatch.setattr(rx.scrubber, "scan", lambda _text: Result())
    assert rx.scrub("abc", 100) == "[redacted aws_key]"


def test_export_scrubs_every_text_field_and_keeps_the_shape(tmp_path: Path) -> None:
    """Reason, command, excerpt and model are scrubbed; unknown fields never reach Brain."""
    trail = tmp_path / "timeline.jsonl"
    write_lines(
        trail,
        tl.start_line("mlx-community/model", 60),
        {
            **tl.step_line(
                1,
                f"use {PLANTED}",
                [{"command": f"echo {PLANTED}"}],
                [{"output": PLANTED, "returncode": 0}],
                excerpts=True,
            ),
            "prompt": "never exported",
        },
        tl.final_line(2, "Submitted", tl.numstat_files("1\t0\tsrc/x.py\n")),
    )
    export = tmp_path / "export"
    export.mkdir()
    assert rx.export_run(export, TASK, 1, trail, running=True)
    view = json.loads((export / "runs" / TASK["id"] / "1.json").read_text())
    assert PLANTED not in json.dumps(view)
    assert "never exported" not in json.dumps(view)
    assert view["model"] == "mlx-community/model"
    assert view["step_limit"] == 60
    assert view["route"] == "local"
    assert view["running"] is True
    assert [s["step"] for s in view["steps"]] == [1, 2]
    assert view["steps"][1]["files"] == [{"path": "src/x.py", "added": 1, "removed": 0}]
    assert oct((export / "runs" / TASK["id"] / "1.json").stat().st_mode & 0o777) == "0o640"


def test_restricted_jobs_and_odd_ids_are_never_exported(tmp_path: Path) -> None:
    """A restricted job stays out of the export; so does an id that is not a plain slug."""
    trail = tmp_path / "timeline.jsonl"
    write_lines(trail, tl.step_line(1, "r", [], [], excerpts=False))
    export = tmp_path / "export"
    export.mkdir()
    assert not rx.export_run(
        export, {"id": "p1", "data_class": "restricted"}, 1, trail, running=True
    )
    assert not rx.export_run(export, {"id": "p2", "data_class": "odd"}, 1, trail, running=True)
    assert not rx.export_run(
        export, {"id": "../escape", "data_class": "public"}, 1, trail, running=True
    )
    assert not rx.export_run(None, TASK, 1, trail, running=True)
    assert not (export / "runs").exists() or not any((export / "runs").iterdir())


def test_export_refuses_a_linked_task_folder(tmp_path: Path) -> None:
    """A symlink where the task's folder should be is not followed."""
    export = tmp_path / "export"
    (export / "runs").mkdir(parents=True)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (export / "runs" / TASK["id"]).symlink_to(elsewhere)
    trail = tmp_path / "timeline.jsonl"
    write_lines(trail, tl.step_line(1, "r", [], [], excerpts=True))
    assert not rx.export_run(export, TASK, 1, trail, running=True)
    assert list(elsewhere.iterdir()) == []


def test_prune_removes_only_timelines_older_than_ninety_days(tmp_path: Path) -> None:
    """Old attempts go, recent ones stay, an emptied task folder goes too."""
    runs = tmp_path / "runs"
    old, new = runs / "a" / "1.json", runs / "b" / "1.json"
    for path in (old, new):
        path.parent.mkdir(parents=True)
        path.write_text("{}")
    long_ago = time.time() - 91 * 86400
    os.utime(old, (long_ago, long_ago))
    assert rx.prune(runs) == 1
    assert not (runs / "a").exists()
    assert new.exists()


def test_queue_exports_while_the_job_runs_and_once_at_the_end(tmp_path: Path) -> None:
    """A slow run is exported while it runs; the last copy says it is no longer running."""
    tq = _load("task_queue")
    export = tmp_path / "export"
    export.mkdir()
    q = tq.Queue(tmp_path / "q", export)
    task = {"id": "slow-job", "data_class": "public", "attempts": 1}
    trail = q.root / "runs" / task["id"] / "1" / "timeline.jsonl"
    trail.parent.mkdir(parents=True)
    write_lines(trail, tl.step_line(1, "first", [], [], excerpts=True))
    script = "import time; time.sleep(0.6); print('{}')"
    proc = tq.subprocess.Popen(
        [sys.executable, "-c", script], stdout=tq.subprocess.PIPE, text=True, start_new_session=True
    )
    seen = []
    original = rx.export_run

    def spy(*args: Any, **kwargs: Any) -> bool:
        seen.append(kwargs["running"])
        return original(*args, **kwargs)

    tq.run_export.EXPORT_EVERY_S = 0.2
    tq.run_export.export_run = spy
    try:
        output = tq.wait_exporting(proc, time.monotonic() + 30, q, task, trail)
        tq.share_timeline(q, task, trail, running=False)
    finally:
        tq.run_export.EXPORT_EVERY_S = 10
        tq.run_export.export_run = original
    assert output.strip() == "{}"
    assert seen[0] is True and seen[-1] is False
    view = json.loads((export / "runs" / "slow-job" / "1.json").read_text())
    assert view["running"] is False
