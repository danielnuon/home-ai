"""Screen reviewer tests as data and launch them only inside the isolated test container."""

import ast
import os
import re
import secrets
import shlex
import shutil
import subprocess
from pathlib import Path

import verdict


def _plain(node: ast.FunctionDef, name: str) -> bool:
    """No signature expressions, decorators, type parameters or injected fixtures."""
    args = node.args
    return node.name == name and not any(
        (
            node.decorator_list,
            node.type_params,
            node.returns,
            args.posonlyargs,
            args.args,
            args.kwonlyargs,
            args.kwarg,
            args.vararg,
            args.defaults,
            args.kw_defaults,
        )
    )


def _check(probe: verdict.Probe) -> None:
    """Parse one bounded test as data, never import it in the queue process."""
    if (
        not isinstance(probe, verdict.Probe)
        or not isinstance(probe.name, str)
        or re.fullmatch(verdict.PROBE_NAME, probe.name) is None
        or not isinstance(probe.code, str)
        or len(probe.code) > verdict.MAX_PROBE_CODE
    ):
        raise ValueError("invalid probe")
    try:
        body = ast.parse(probe.code.strip("\n").rstrip()).body
    except (SyntaxError, ValueError, RecursionError):
        raise ValueError("invalid source") from None
    if (
        not body
        or not isinstance(body[-1], ast.FunctionDef)
        or not _plain(body[-1], probe.name)
        or any(not isinstance(node, (ast.Import, ast.ImportFrom)) for node in body[:-1])
    ):
        raise ValueError("expected imports and one plain test")


def module_text(probes: tuple[verdict.Probe, ...]) -> str:
    """Validate the reviewer's tests before copying them into a disposable checkout.

    Args:
        probes: Test names and their source from a parsed verdict.

    Returns:
        The module text in verdict order.

    Raises:
        ValueError: A name, test, count or signature is invalid.
    """
    if not isinstance(probes, tuple) or not 1 <= len(probes) <= verdict.MAX_PROBES:
        raise ValueError("invalid count")
    seen: set[str] = set()
    for probe in probes:
        _check(probe)
        if probe.name in seen:
            raise ValueError("duplicate probe")
        seen.add(probe.name)
    return verdict.probe_module(probes)


def _checkout(source: Path, folder: Path, sha: str) -> None:
    """Use only the supervisor's own object store. Do not copy Git metadata into the sandbox."""
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError("invalid review commit")
    repo = folder / "repo"
    # No user config, filters, hooks, inherited index, replacement refs or network fetch.
    env = {
        "PATH": os.environ["PATH"],
        "HOME": str(folder),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_NO_REPLACE_OBJECTS": "1",
        "GIT_ALLOW_PROTOCOL": "file",
        "GIT_TERMINAL_PROMPT": "0",
    }
    steps = (
        ["clone", "-q", "--no-hardlinks", "--no-checkout", "--local", "--", str(source), str(repo)],
        ["-C", str(repo), "checkout", "-q", "--detach", sha, "--"],
    )
    for args in steps:
        subprocess.run(
            ["git", "-c", "core.hooksPath=/dev/null", *args],
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=60,
            check=True,
        )
    shutil.rmtree(repo / ".git")


# This fixed program runs only in Docker. Load pytest before placing the reviewed tree
# on sys.path. Silence arbitrary output and require the entire ordered pytest lifecycle,
# including teardown. A zero exit during collection or a skipped test proves nothing.
_RUNNER = """
import os, sys
out = os.dup(1)
with open(os.devnull, "wb") as sink:
    os.dup2(sink.fileno(), 1)
    os.dup2(sink.fileno(), 2)
import pytest

stamp, *names = sys.argv[1:]
events = []
class Reports:
    def pytest_runtest_logreport(self, report):
        passed = report.passed and not hasattr(report, "wasxfail")
        events.append((report.nodeid, report.when, passed))

sys.path.extend(["/work/src", "/work"])
expected = [("_factory_probes.py::" + name, phase, True)
            for name in names for phase in ("setup", "call", "teardown")]
result = pytest.main(["-c", "/dev/null", "--rootdir=/work", "--noconftest",
                      "-p", "no:cacheprovider", "-p", "no:terminal", "-s",
                      "--assert=plain", "_factory_probes.py"], plugins=[Reports()])
if result != 0 or not expected or events != expected:
    sys.exit(1)
os.write(out, (stamp + chr(10)).encode("ascii"))
"""


def _invocation(probes: tuple[verdict.Probe, ...]) -> tuple[str, str]:
    """Only fixed code, a completion marker and checked names cross the command line."""
    stamp = "finished-" + secrets.token_hex(16)
    args = ["python", "-I", "-B", "-c", _RUNNER, stamp, *(p.name for p in probes)]
    return "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 " + shlex.join(args), stamp
