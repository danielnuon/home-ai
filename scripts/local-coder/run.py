"""Run one scoped coding task on the local model, inside a contained sandbox (decision 226).

The builder (a Claude thread) writes a task spec; this script hands it to mini-swe-agent driven by
the resident Qwen3.6-35B-A3B on the local mlx-lm server, and returns a patch for the builder to
review. Nothing here commits, pushes or opens a pull request.

What happens, in order:

1. The repository is cloned at ``--base`` into a fresh task folder under ``work/local-coder/``.
   The agent never sees the real checkout or its ``.git`` remotes.
2. The mlx-lm server is started on 127.0.0.1 if it is not already up (and stopped again at the
   end if this run started it, so no model stays resident beside the platform's own pool).
3. A container is started from ``aip-coder:py312`` with no network, a read-only root, every
   capability dropped, a numeric non-root user, the class's memory and CPU limits, the
   development lane's cgroup and only the task folder mounted. Its settings are checked with the
   Docker API proxy's own ``check_create`` rules (spec 10.5); any problem stops the run.
4. The agent runs, every command in that container, under a step and wall-time limit.
5. The diff against ``--base`` is written to ``patch.diff`` with a ``result.json`` that lists
   the files touched and any outside the spec's ``allowed_paths``.

Usage (from the local-coder venv, see README.md):

    run.py --repo ~/home-ai/repo --spec task.md [--base origin/main] [--class test]
"""

import argparse
import datetime
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import litellm
import yaml
from minisweagent.agents.default import DefaultAgent
from minisweagent.environments.docker import DockerEnvironment
from minisweagent.models.litellm_model import LitellmModel

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plan_check
import work_plan
from coach import Coach, add_note, checks_script, install_command
from job_usage import latest_speed, usage_for_run
from lead import give, keep, keep_originals, lead_file
from review_diff import write_change
from sandbox_kills import killed, oom_kills
from shim import PLATFORM_PY, start_shim, worker_up
from tidy import tidy_command
from timeline import Timeline, stated_reason
from trim import Trimmer

litellm.suppress_debug_info = True  # its cost-lookup notices for an unpriced local model

HERE = Path(__file__).resolve().parent
MODEL = "mlx-community/Qwen3.6-35B-A3B-OptiQ-4bit"
"""The resident CONVERSE/CODE model (decision 220, CDR-0002). Not Qwen3-Coder: it followed 2 of 3
injected instructions in the Phase 0a probe."""
PORT = int(os.environ.get("LOCAL_CODER_PORT", "8420"))
IMAGE = "aip-coder:py312"
CLI_CONFIG_PATH = "/etc/aiplatform/cli-config.json"
DATA_ROOT = (
    Path("/Volumes/Data") if Path("/Volumes/Data/work").is_dir() else Path("/var/aiplatform/data")
)
TASKS = DATA_ROOT / "work" / "local-coder"
MLX_SERVER = Path.home() / "hw" / "bin" / "mlx_lm.server"
CLASSES = {"test": (2, 1024), "build": (4, 3072)}
"""Container classes from policy.yaml (cpus, mem_mb); the proxy check confirms them."""
LANE = "development"


def parse_spec(text: str) -> dict:
    """The spec's YAML front matter (between ``---`` lines); empty when there is none."""
    match = re.match(r"^---\n(.*?)\n---\n", text, re.DOTALL)
    return yaml.safe_load(match.group(1)) or {} if match else {}


def server_up() -> bool:
    """True when the local model server answers on loopback."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/v1/models", timeout=2):
            return True
    except OSError:
        return False


def start_server(
    log: Path, review_model: str = "", *, quick: bool = False
) -> tuple[subprocess.Popen | None, str, int]:
    """The model endpoint for this run: (process to stop or None, API key, port).

    An mlx-lm server already up is reused; with the platform's MLX worker up, the shim fronts
    it; otherwise a stock mlx-lm server is started for the run.
    """
    if review_model:
        if not worker_up():
            sys.exit("a review needs the MLX worker, which is not up")
        try:
            return start_shim(log, review_model)
        except RuntimeError as err:
            sys.exit(str(err))
    if server_up():
        return None, "local", PORT
    if worker_up():
        try:
            return start_shim(log, quick=quick)
        except RuntimeError as err:
            sys.exit(str(err))
    env = os.environ | {"HF_HOME": str(Path.home() / "hf"), "HF_HUB_OFFLINE": "1"}
    # Qwen's recommended sampling for coding in thinking mode.
    cmd = [
        str(MLX_SERVER),
        "--model",
        MODEL,
        "--host",
        "127.0.0.1",
        "--port",
        str(PORT),
        "--temp",
        "0.6",
        "--top-p",
        "0.95",
        "--top-k",
        "20",
        "--max-tokens",
        "8192",
    ]
    proc = subprocess.Popen(cmd, env=env, stdout=log.open("w"), stderr=subprocess.STDOUT)
    for _ in range(90):
        if server_up():
            return proc, "local", PORT
        if proc.poll() is not None:
            break
        time.sleep(2)
    proc.terminate()
    sys.exit(f"the model server did not start; see {log}")


# How long the agent's container may take to go away before the run ends without a patch.
GONE_TIMEOUT_S = 120


class CheckedDockerEnvironment(DockerEnvironment):
    """mini-swe-agent's Docker environment, refusing a container the platform proxy would refuse."""

    def _start_container(self) -> None:
        super()._start_container()
        problems = proxy_problems(self.container_id)
        if problems:
            subprocess.run(["docker", "rm", "-f", self.container_id], capture_output=True)
            self.container_id = None
            sys.exit("container refused by the containment rules:\n- " + "\n- ".join(problems))
        refusal = cli_config_refusal(self.container_id)
        if refusal:
            subprocess.run(["docker", "rm", "-f", self.container_id], capture_output=True)
            self.container_id = None
            sys.exit(refusal)


def proxy_problems(container_id: str) -> list[str]:
    """Run the Docker API proxy's ``check_create`` on the container as Docker created it."""
    info = json.loads(
        subprocess.run(
            ["docker", "inspect", container_id], capture_output=True, text=True, check=True
        ).stdout
    )[0]
    host = dict(info["HostConfig"])
    # Docker reports its default masked and read-only paths; the rule only refuses overrides.
    host.pop("MaskedPaths", None)
    host.pop("ReadonlyPaths", None)
    body = {"HostConfig": host, "Labels": info["Config"]["Labels"], "User": info["Config"]["User"]}
    check = (
        "import json,sys\n"
        "from aiplatform.docker_api_proxy.rules import check_create\n"
        "from aiplatform.isolation.paths import choose_data_root\n"
        "from aiplatform.policy import load_policy\n"
        "print(json.dumps(check_create(json.load(sys.stdin), load_policy(), choose_data_root())))\n"
    )
    out = subprocess.run(
        [PLATFORM_PY, "-I", "-c", check],
        input=json.dumps(body),
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return json.loads(out)


def cli_config_refusal(container_id: str) -> str | None:
    """Compare the image's CLI config with the one generated from policy (spec v2 §4.6).

    Args:
        container_id: The started sandbox container.

    Returns:
        None when the two match byte for byte, else why the job must not start. A missing or
        unreadable file is a mismatch.
    """
    found = subprocess.run(
        ["docker", "exec", container_id, "cat", CLI_CONFIG_PATH], capture_output=True, text=True
    )
    want = subprocess.run(
        [PLATFORM_PY, "-I", str(HERE / "image" / "write_cli_config.py"), "--model", MODEL],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    if found.returncode != 0 or found.stdout != want:
        return f"the CLI config in {IMAGE} differs from policy; rebuild the image (README)"
    return None


def run_args(task_dir: Path, cls: str) -> list[str]:
    """`docker run` options for a contained sandbox: what the Docker API proxy accepts."""
    cpus, mem = CLASSES[cls]
    return [
        "--rm",
        "--network",
        "none",
        "--read-only",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--user",
        f"{os.getuid()}:{os.getgid()}",
        "--memory",
        f"{mem}m",
        "--memory-swap",
        f"{mem}m",
        "--cpus",
        str(cpus),
        "--pids-limit",
        "512",
        "--cgroup-parent",
        f"aip-{LANE}.slice",
        "--label",
        "aiplatform.managed=1",
        "--label",
        f"aiplatform.class={cls}",
        "--label",
        f"aiplatform.lane={LANE}",
        "-v",
        f"{task_dir / 'repo'}:/work",
        "--tmpfs",
        "/tmp:rw,size=512m",
    ]


def git(repo: Path, *args: str) -> str:
    """Run git in ``repo`` and return its output."""
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True
    ).stdout


def remove_container(container: str) -> None:
    """Remove the agent's container and return only once Docker no longer lists it.

    mini-swe-agent's own cleanup stops it in the background. While a process in it still runs, it
    can swap a folder for a link just as git reads it, and a host file would end up in the patch.
    An answer Docker could not give is not a "gone", so it keeps asking and then ends the run.
    """
    deadline = time.monotonic() + GONE_TIMEOUT_S
    listing = ["docker", "ps", "-aq", "--no-trunc", "--filter", f"id={container}"]
    while container and time.monotonic() < deadline:
        subprocess.run(["docker", "rm", "-f", container], capture_output=True, timeout=60)
        left = subprocess.run(listing, capture_output=True, text=True, timeout=60)
        if left.returncode == 0 and not left.stdout.strip():
            return
        time.sleep(1)
    sys.exit("the agent's container could not be removed; no patch was made")


def refuse_submodules(folder: Path) -> None:
    """End the run when the kept git folder's index holds a submodule.

    ``git add`` runs git inside a submodule's folder, with the config the agent could write there.
    """
    entries = git(folder, "ls-files", "--stage", "-z").split("\0")
    found = [entry.partition("\t")[2] for entry in entries if entry.startswith("160000 ")]
    if found:
        sys.exit("submodules are not allowed; no patch was made: " + ", ".join(found)[:200])


def keep_git(repo: Path, folder: Path) -> None:
    """Copy ``repo``'s git folder out of the agent's reach, before the agent starts."""
    shutil.copytree(repo / ".git", folder / ".git", symlinks=True)


def stage_all(repo: Path, folder: Path) -> None:
    """Stage every file of ``repo`` in the kept git folder, which the clone can't change; modes stay."""  # noqa: E501
    kept = (folder / ".git").resolve()
    git(repo, "-c", "core.fileMode=false", "--git-dir", str(kept), "--work-tree", ".", "add", "-A")


def staged_changes(repo: Path, base_sha: str) -> tuple[str, list[str], str]:
    """The staged patch, touched paths and numstat against ``base_sha``, renames split.

    Every call passes ``--no-renames`` so a moved file shows as a deletion of the old path and
    a creation of the new one, in the patch and in the touched list. Paths come from
    ``--name-only -z`` (NUL-separated), so a path with spaces stays one entry.
    """
    patch = git(repo, "diff", "--cached", "--no-renames", "--binary", base_sha)
    touched = [
        p
        for p in git(repo, "diff", "--cached", "--no-renames", "--name-only", "-z", base_sha).split(
            "\0"
        )
        if p
    ]
    numstat = git(repo, "diff", "--cached", "--no-renames", "--numstat", base_sha)
    return patch, touched, numstat


class TrimmedModel(LitellmModel):
    """The model behind the shim, sent a conversation that fits its context target."""

    def __init__(self, **kwargs: object) -> None:
        """Set the model up as LitellmModel does, with nothing shortened yet."""
        super().__init__(**kwargs)
        self._trimmer = Trimmer()

    def _prepare_messages_for_api(self, messages: list[dict]) -> list[dict]:
        """What is sent; the agent's own messages, and so the trajectory, stay whole."""
        return self._trimmer.fit(super()._prepare_messages_for_api(messages))


class TimelineAgent(DefaultAgent):
    """The default agent, appending one timeline line per step for Brain (decision 257)."""

    ruled = False
    """Whether this run's prompt held the quality rules; see ``run_and_tidy``."""
    led = False
    """Whether this run could look at the files of the attempt before it."""
    coach: Coach | None = None
    """Set for a run with checks: it adds a note when the agent repeats itself or runs late."""

    def __init__(
        self, *args: object, timeline: Timeline, model_log: Path, **kwargs: object
    ) -> None:
        """Keep the timeline and model log; everything else goes to DefaultAgent."""
        super().__init__(*args, **kwargs)
        self.timeline = timeline
        self.model_log = model_log
        self.exit_137 = 0

    def execute_actions(self, message: dict) -> list[dict]:
        """Run the step's commands as DefaultAgent does, then record the step."""
        actions = message.get("extra", {}).get("actions", [])
        outputs: list[dict] = []
        try:
            for action in actions:
                outputs.append(self.env.execute(action))
        finally:  # a command that times out or fails to run is still on the timeline
            self.exit_137 += killed(outputs)
            self.timeline.step(
                self.n_calls,
                stated_reason(message),
                actions,
                outputs,
                tokens_per_second=latest_speed(self.model_log),
            )
        seen = self.model.format_observation_messages(message, outputs, self.get_template_vars())
        if self.coach is not None:
            seen = add_note(seen, self.coach.note(outputs, self._used(), self._steps_left()))
        return self.add_messages(*seen)

    def _steps_left(self) -> int:
        """Steps the agent may still take."""
        return max(0, self.config.step_limit - self.n_calls)

    def _used(self) -> float:
        """The share of the step limit or of the time limit that is gone, whichever is more."""
        minutes = (time.time() - self._start_time) / max(1, self.config.wall_time_limit_seconds)
        return max(self.n_calls / max(1, self.config.step_limit), minutes)


def make_agent(
    model: LitellmModel,
    env: DockerEnvironment,
    args: argparse.Namespace,
    config: dict,
    task_dir: Path,
) -> tuple[TimelineAgent, Timeline]:
    """The agent under the run's limits, and the timeline it writes for Brain."""
    timeline = Timeline(args.timeline, excerpts=not args.no_excerpts)
    timeline.start(args.review_model or MODEL, args.steps)
    agent = TimelineAgent(
        model,
        env,
        timeline=timeline,
        **config["agent"],
        step_limit=args.steps,
        cost_limit=0,
        wall_time_limit_seconds=args.minutes * 60,
        output_path=task_dir / "trajectory.json",
        model_log=task_dir / "model-server.log",
    )
    return agent, timeline


def coin() -> bool:
    """True for half of the runs."""
    return secrets.randbelow(2) == 1


def is_coding(args: argparse.Namespace, meta: dict) -> bool:
    """Whether this run writes code: not a review, and not a work item's plan."""
    return not args.review_model and meta.get("job", "code") == "code"


def quick_coin(args: argparse.Namespace, meta: dict) -> bool | None:
    """Whether this coding run thinks shorter; ``metrics.jsonl`` tells the halves apart.

    None, so in neither half, for other runs and when no shim is there to set the length
    (``start_server`` uses it only in front of the platform's worker).
    """
    if not is_coding(args, meta) or server_up() or not worker_up():
        return None
    return coin()


def run_and_tidy(
    agent: TimelineAgent, spec_text: str, meta: dict, args: argparse.Namespace
) -> dict:
    """Give the agent its helpers, run it, then sort imports and format the spec's Python files.

    A coding run gets one command for every check, the coach's notes, and its files as they were.
    A coin decides whether its prompt also holds the quality rules, and ``metrics.jsonl`` records
    it, so the two halves of the same days' work show what they are worth. A review gets none of it.
    """
    allowed = [] if args.review_model else meta.get("allowed_paths") or []
    script = "" if args.review_model else checks_script(meta.get("checks") or [], allowed)
    agent.ruled = is_coding(args, meta) and coin()
    copied = agent.env.execute({"command": keep_originals(allowed)}) if allowed else {}
    if work_plan.PLAN_CHECK in (meta.get("checks") or []):
        for command in plan_check.install_commands():
            agent.env.execute({"command": command})
    if script:
        agent.env.execute({"command": install_command(script)})
        agent.coach = Coach()
    lead = args.lead and lead_file(args.lead, args.base_sha)
    agent.led = bool(lead) and give(agent.env.container_id, lead)
    outcome = agent.run(
        spec_text,
        helped=bool(script),
        led=agent.led,
        originals="kept" in str(copied.get("output")),
        ruled=agent.ruled,
    )
    command = tidy_command(allowed)
    if command:
        agent.env.execute({"command": command})
    return outcome


def parse_args() -> argparse.Namespace:
    """The command line."""
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repo", type=Path, required=True)
    ap.add_argument("--spec", type=Path, required=True)
    ap.add_argument("--base", default="origin/main")
    ap.add_argument("--class", dest="cls", choices=sorted(CLASSES), default="test")
    ap.add_argument("--steps", type=int, default=60)
    ap.add_argument("--minutes", type=int, default=30)
    ap.add_argument("--timeline", type=Path, help="append one JSON line per step here")
    ap.add_argument(
        "--no-excerpts", action="store_true", help="keep no command output (restricted jobs)"
    )
    ap.add_argument(
        "--review-model",
        default="",
        help="review with this worker model instead of the coder's",
    )
    ap.add_argument("--review-base", default="", help="the commit the reviewed change starts from")
    ap.add_argument("--lead", type=Path, help="the failed attempt's task folder, to look at")
    return ap.parse_args()


def paths_outside(touched: list[str], allowed: list[str]) -> list[str]:
    """The touched paths the spec does not allow; none when it names no paths."""
    if not allowed:
        return []
    return [
        p for p in touched if not any(p == a or p.startswith(a.rstrip("/") + "/") for a in allowed)
    ]


def main() -> None:
    """Clone, contain, run the agent, and write the patch and result for review."""
    args = parse_args()

    spec_text = args.spec.read_text()
    meta = parse_spec(spec_text)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    task_dir = TASKS / f"{stamp}-{meta.get('id', 'task')}-{secrets.token_hex(3)}"
    task_dir.mkdir(parents=True)
    (task_dir / "spec.md").write_text(spec_text)

    # A clean clone at the base: the agent sees no remotes, hooks or other branches.
    base_sha = args.base_sha = git(args.repo.resolve(), "rev-parse", args.base).strip()
    subprocess.run(
        [
            "git",
            "clone",
            "-q",
            "--no-hardlinks",
            "--no-checkout",
            str(args.repo.resolve()),
            str(task_dir / "repo"),
        ],
        check=True,
    )
    repo = task_dir / "repo"
    # A clone copies branches, not remote-tracking refs, so a base such as origin/<branch> must
    # be fetched into the task clone by its full ref name before it can be checked out.
    full_ref = git(args.repo.resolve(), "rev-parse", "--symbolic-full-name", args.base).strip()
    if full_ref:
        git(repo, "fetch", "-q", "origin", f"+{full_ref}:refs/local-coder/base")
    git(repo, "checkout", "-q", "--detach", base_sha)
    git(repo, "remote", "remove", "origin")
    shutil.rmtree(repo / ".git" / "hooks", ignore_errors=True)
    host = task_dir / "host"
    keep_git(repo, host)
    refuse_submodules(host)
    if args.review_model:
        write_change(repo, args.review_base, base_sha)

    server, api_key, port = start_server(
        task_dir / "model-server.log",
        args.review_model,
        quick=bool(quick := quick_coin(args, meta)),
    )
    config = yaml.safe_load((HERE / "agent.yaml").read_text())
    model = TrimmedModel(
        model_name=f"openai/{args.review_model or MODEL}",
        model_kwargs={
            "api_base": f"http://127.0.0.1:{port}/v1",
            "api_key": api_key,
            "drop_params": True,
            "max_tokens": 8192,
        },
        cost_tracking="ignore_errors",
        **config.get("model", {}),
    )
    env = CheckedDockerEnvironment(
        image=IMAGE,
        cwd="/work",
        env={"PYTHONPATH": "/work/src:/work"},
        timeout=300,
        run_args=run_args(task_dir, args.cls),
        container_timeout=f"{args.minutes + 5}m",
    )
    agent, timeline = make_agent(model, env, args, config, task_dir)
    started = time.time()
    try:
        outcome = run_and_tidy(agent, spec_text, meta, args)
    finally:
        kills = oom_kills(env.container_id)  # the count goes away with the container
        env.cleanup()
        if server:
            server.terminate()

    # The patch is made on the host with the git folder kept before the agent started. The agent
    # could write the clone's own .git, so no host git command reads that folder again. Nothing may
    # still run in the container while git reads the clone's files.
    remove_container(env.container_id)
    stage_all(repo, host)
    refuse_submodules(host)
    patch, touched, numstat = staged_changes(host, base_sha)
    (task_dir / "patch.diff").write_text(patch)
    timeline.final(
        agent.n_calls,
        outcome.get("exit_status"),
        numstat,
    )
    outside = paths_outside(touched, meta.get("allowed_paths") or [])
    keep(host, [p for p in touched if p not in outside], lead_file(task_dir, base_sha))
    result = {
        "task_dir": str(task_dir),
        "base": base_sha,
        "model": args.review_model or MODEL,
        "exit_status": outcome.get("exit_status"),
        "steps": agent.n_calls,
        "minutes": round((time.time() - started) / 60, 1),
        "files_touched": touched,
        "outside_allowed_paths": outside,
        "submission": (outcome.get("submission") or "")[-2000:],
        "usage": usage_for_run(task_dir / "model-server.log"),
        "led": agent.led,
        "quick": quick,
        "ruled": agent.ruled,
        "sandbox": {"oom_kills": kills, "exit_137": agent.exit_137},
    }
    (task_dir / "result.json").write_text(json.dumps(result, indent=2))
    with (TASKS / "runs.jsonl").open("a") as ledger:
        ledger.write(json.dumps({k: v for k, v in result.items() if k != "submission"}) + "\n")
    sys.stdout.write(json.dumps(result, indent=2) + "\n")
    shutil.rmtree(host, ignore_errors=True)


if __name__ == "__main__":
    main()
