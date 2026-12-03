"""A small stand-in for launchd's KeepAlive, so the watchdog can be tested on real processes.

It starts each service's command, starts it again whenever it exits (as KeepAlive does), and
counts runs the way ``launchctl print`` reports them. ``stop`` behaves like ``launchctl
disable`` followed by ``bootout``: the process is killed and never started again.
"""

import subprocess
import threading
import time
from dataclasses import dataclass, field

from aiplatform.watchdog.control import ServiceState


@dataclass
class _Job:
    command: list[str]
    runs: int = 0
    process: subprocess.Popen[bytes] | None = None
    disabled: bool = False
    lock: threading.Lock = field(default_factory=threading.Lock)


class Supervisor:
    """Keeps commands running and implements the watchdog's `ServiceControl`."""

    def __init__(self, jobs: dict[str, list[str]], throttle_s: float = 0.05) -> None:
        """Supervise ``label -> command``, restarting after ``throttle_s`` seconds."""
        self.jobs = {label: _Job(command) for label, command in jobs.items()}
        self.throttle_s = throttle_s
        self._threads = [
            threading.Thread(target=self._keep_alive, args=(job,), daemon=True)
            for job in self.jobs.values()
        ]
        for thread in self._threads:
            thread.start()

    def _keep_alive(self, job: _Job) -> None:
        while True:
            with job.lock:
                if job.disabled:
                    return
                job.process = subprocess.Popen(job.command)
                job.runs += 1
                process = job.process
            process.wait()
            time.sleep(self.throttle_s)

    def state(self, label: str) -> ServiceState | None:
        """Running state, pid and run count, like ``launchctl print``."""
        job = self.jobs[label]
        with job.lock:
            if job.disabled:
                return None
            running = job.process is not None and job.process.poll() is None
            pid = job.process.pid if running and job.process else None
            return ServiceState(running=running, pid=pid, runs=job.runs)

    def restart(self, label: str) -> None:
        """Kill the process; the keep-alive loop starts it again."""
        job = self.jobs[label]
        with job.lock:
            if job.process:
                job.process.kill()

    def stop(self, label: str) -> None:
        """Disable and kill; never restarted."""
        job = self.jobs[label]
        with job.lock:
            job.disabled = True
            if job.process:
                job.process.kill()
                job.process.wait()

    def shutdown(self) -> None:
        """Stop every job."""
        for label in self.jobs:
            self.stop(label)
