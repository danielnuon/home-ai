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
import socket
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
from job_usage import usage_for_run
from timeline import Timeline, stated_reason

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
PLATFORM_PY = "/opt/aiplatform/venv/bin/python"
MLX_SERVER = Path.home() / "hw" / "bin" / "mlx_lm.server"
CLASSES = {"test": (2, 1024), "build": (4, 3072)}
"""Container classes from policy.yaml (cpus, mem_mb); the proxy check confirms them."""
LANE = "development"
SHIM_PORT = int(os.environ.get("LOCAL_CODER_SHIM_PORT", "0"))
"""0: each run's shim takes a free loopback port, so two runs can share the worker at once."""
WORKER_TOKEN = Path.home() / "Library" / "Application Support" / "aiplatform" / "worker.token"
"""The worker token the installer gives the Owner (decision 224); the shim presents it."""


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


def worker_up() -> bool:
    """True when the platform's MLX worker answers its health check on 127.0.0.1:8402."""
    try:
        with urllib.request.urlopen("http://127.0.0.1:8402/health", timeout=2):
            return True
    except OSError:
        return False


def free_port() -> int:
    """A loopback port nothing is listening on now."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def start_shim(log: Path) -> tuple[subprocess.Popen, str, int]:
    """Start `worker_shim.py` in front of the running MLX worker; returns it and its key.

    The worker already holds the resident model, so the agent's calls go to it, at batch
    priority, instead of to a second copy (decision 224).
    """
    if not WORKER_TOKEN.is_file():
        sys.exit(f"the MLX worker is up but its token is not at {WORKER_TOKEN}")
    key = secrets.token_urlsafe(32)
    port = SHIM_PORT or free_port()
    cmd = [PLATFORM_PY, "-I", str(HERE / "worker_shim.py"), "--port", str(port),
           "--token-file", str(WORKER_TOKEN)]  # fmt: skip
    env = {"PATH": os.environ.get("PATH", ""), "LOCAL_CODER_SHIM_KEY": key}
    proc = subprocess.Popen(cmd, env=env, stdout=log.open("w"), stderr=subprocess.STDOUT)
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/v1/models", headers={"Authorization": f"Bearer {key}"}
    )
    for _ in range(30):
        try:
            with urllib.request.urlopen(request, timeout=2):
                return proc, key, port
        except OSError:
            if proc.poll() is not None:
                break
            time.sleep(1)
    proc.terminate()
    sys.exit(f"the worker shim did not start; see {log}")


def start_server(log: Path) -> tuple[subprocess.Popen | None, str, int]:
    """The model endpoint for this run: (process to stop or None, API key, port).

    An mlx-lm server already up is reused; with the platform's MLX worker up, the shim fronts
    it; otherwise a stock mlx-lm server is started for the run.
    """
    if server_up():
        return None, "local", PORT
    if worker_up():
        return start_shim(log)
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


def reset_git(repo: Path, config: bytes) -> None:
    """Put back the task clone's git config and remove any hooks the agent added."""
    (repo / ".git" / "config").write_bytes(config)
    shutil.rmtree(repo / ".git" / "hooks", ignore_errors=True)


class TimelineAgent(DefaultAgent):
    """The default agent, appending one timeline line per step for Brain (decision 257)."""

    def __init__(self, *args: object, timeline: Timeline, **kwargs: object) -> None:
        """Keep the timeline to write to; everything else goes to DefaultAgent."""
        super().__init__(*args, **kwargs)
        self.timeline = timeline

    def execute_actions(self, message: dict) -> list[dict]:
        """Run the step's commands as DefaultAgent does, then record the step."""
        actions = message.get("extra", {}).get("actions", [])
        outputs: list[dict] = []
        try:
            for action in actions:
                outputs.append(self.env.execute(action))
        finally:  # a command that times out or fails to run is still on the timeline
            self.timeline.step(self.n_calls, stated_reason(message), actions, outputs)
        return self.add_messages(
            *self.model.format_observation_messages(message, outputs, self.get_template_vars())
        )


def make_agent(
    model: LitellmModel,
    env: DockerEnvironment,
    args: argparse.Namespace,
    config: dict,
    task_dir: Path,
) -> tuple[TimelineAgent, Timeline]:
    """The agent under the run's limits, and the timeline it writes for Brain."""
    timeline = Timeline(args.timeline, excerpts=not args.no_excerpts)
    timeline.start(MODEL, args.steps)
    agent = TimelineAgent(
        model,
        env,
        timeline=timeline,
        **config["agent"],
        step_limit=args.steps,
        cost_limit=0,
        wall_time_limit_seconds=args.minutes * 60,
        output_path=task_dir / "trajectory.json",
    )
    return agent, timeline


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
    return ap.parse_args()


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
    base_sha = git(args.repo.resolve(), "rev-parse", args.base).strip()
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
    git_config = (repo / ".git" / "config").read_bytes()

    server, api_key, port = start_server(task_dir / "model-server.log")
    config = yaml.safe_load((HERE / "agent.yaml").read_text())
    model = LitellmModel(
        model_name=f"openai/{MODEL}",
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
        outcome = agent.run(spec_text)
    finally:
        env.cleanup()
        if server:
            server.terminate()

    # The patch is made on the host, from the task clone, so the agent cannot shape it. The agent
    # could write the clone's .git too, so its config and hooks are put back first: host git must
    # not pick up an fsmonitor, hooks path or filter the agent planted.
    reset_git(repo, git_config)
    git(repo, "add", "-A")
    patch = git(repo, "diff", "--cached", "--binary", base_sha)
    (task_dir / "patch.diff").write_text(patch)
    touched = git(repo, "diff", "--cached", "--name-only", base_sha).split()
    timeline.final(
        agent.n_calls,
        outcome.get("exit_status"),
        git(repo, "diff", "--cached", "--numstat", base_sha),
    )
    allowed = meta.get("allowed_paths") or []
    outside = (
        [
            p
            for p in touched
            if not any(p == a or p.startswith(a.rstrip("/") + "/") for a in allowed)
        ]
        if allowed
        else []
    )
    result = {
        "task_dir": str(task_dir),
        "base": base_sha,
        "model": MODEL,
        "exit_status": outcome.get("exit_status"),
        "steps": agent.n_calls,
        "minutes": round((time.time() - started) / 60, 1),
        "files_touched": touched,
        "outside_allowed_paths": outside,
        "submission": (outcome.get("submission") or "")[-2000:],
        "usage": usage_for_run(task_dir / "model-server.log"),
    }
    (task_dir / "result.json").write_text(json.dumps(result, indent=2))
    with (TASKS / "runs.jsonl").open("a") as ledger:
        ledger.write(json.dumps({k: v for k, v in result.items() if k != "submission"}) + "\n")
    sys.stdout.write(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
