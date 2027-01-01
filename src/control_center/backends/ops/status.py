"""System, Services and Backups from the operations daemon and the watchdog (Phase 8).

What the watchdog measures (memory pressure, swap, the thermal step, each drive against its
thresholds, degraded modes, the heartbeat, each watched service) is shown as measured. What no
built service measures yet (memory zones, container lanes, CPU shares, the model-time floor,
restore points) is shown empty or "not measured yet", never as a fixture figure (decision 222).
"""

from datetime import datetime
from math import isinf, isnan
from typing import Any

from aiplatform.operations.resources import (
    DEVELOPMENT_FLOOR_GB,
    DISK_THRESHOLDS,
    MODEL_TIME_FLOOR_PCT,
    next_disk_action,
)
from control_center.backends.errors import ConflictError
from control_center.backends.mock.status import MockStatusAggregator
from control_center.backends.mock.world import MockWorld
from control_center.backends.ops.client import OpsClient
from control_center.backends.ops.hardware import measured_hardware
from control_center.backends.protocols import StatusAggregator
from control_center.contract.common import Metric, Row, StatusLabel
from control_center.contract.status import (
    BackupsOverview,
    CpuClass,
    DriveUse,
    ModelsOverview,
    ModelTimeShare,
    PoolState,
    PrunePlan,
    RestoreDrill,
    ServiceGroup,
    ServiceRow,
    ServicesOverview,
    SystemOverview,
    Thermal,
)

NOT_MEASURED = "not measured yet"


def _format_swap(value: Any) -> str:
    """Format swap_gb into the GB alert string or NOT_MEASURED."""
    if value is None or isinstance(value, bool) or not isinstance(value, (int, float)):
        return NOT_MEASURED
    if isinstance(value, float) and (isnan(value) or isinf(value)):
        return NOT_MEASURED
    if value < 0 or value > 9007199254740991:
        return NOT_MEASURED
    return f"{value} GB · alert at 2 GB"


CPU_CLASSES = [
    CpuClass(
        name="Interactive",
        members="MLX worker, model router, pipeline engine, gate, Brain",
        share=NOT_MEASURED,
        setting="ProcessType: Interactive",
    ),
    CpuClass(
        name="Standard",
        members="Colima VM, tool server, watchdog, every other service",
        share=NOT_MEASURED,
        setting="default",
    ),
    CpuClass(
        name="Background",
        members="Backups, audit-chain check, pruning",
        share=NOT_MEASURED,
        setting="taskpolicy -b (background, throttled I/O)",
    ),
]
"""The 8.11.3 classes as configured; the share column waits for the metrics collector."""
SERVICE_NAMES = {
    "secrets-broker": "Secrets broker",
    "audit-logger": "Audit logger",
    "approval-gate": "Approval gate",
    "brain": "Brain",
    "tool-server": "Tool server",
    "egress-proxy": "Egress proxy",
    "web-lookup": "Web lookups",
    "scheduler": "Scheduler",
}
STATE_WORDS = {
    "running": StatusLabel(status="healthy", label="Running"),
    "not_running": StatusLabel(status="attention", label="Not running"),
    "not_loaded": StatusLabel(status="neutral", label="Not installed"),
    "stopped_crash_loop": StatusLabel(status="problem", label="Stopped: crash loop"),
}
THERMAL_WORDS = {
    "nominal": "healthy",
    "fair": "healthy",
    "serious": "attention",
    "critical": "problem",
}


def _dict(value: object) -> dict[str, Any]:
    return dict(value) if isinstance(value, dict) else {}


def _list(value: object) -> list[Any]:
    return list(value) if isinstance(value, list) else []


def _ago(stamp: str | None, now: datetime) -> str:
    if not stamp:
        return "never"
    minutes = int((now - datetime.fromisoformat(stamp)).total_seconds() // 60)
    return "just now" if minutes < 1 else f"{minutes} min ago"


class OpsStatus(MockStatusAggregator):
    """The status aggregator with Phase 8's pages read from the real services.

    The Models page and anything else keep their earlier source (`models_from`).
    """

    def __init__(
        self, world: MockWorld, client: OpsClient, models_from: StatusAggregator | None = None
    ) -> None:
        """Read operations through `client`; Models from `models_from` when given."""
        super().__init__(world)
        self._client = client
        self._models_from = models_from

    def models(self) -> ModelsOverview:
        """The Models page from its own source (Phase 2 and 5)."""
        return self._models_from.models() if self._models_from else super().models()

    def _ops(self) -> dict[str, Any]:
        return _dict(self._client.call("operations.status"))

    def hardware_stamp(self) -> str | None:
        """Give the watcher just the time of the last valid sample, never the payload."""
        sample = measured_hardware(self._ops())
        return sample.sampled_at.isoformat() if sample is not None else None

    def banners(self) -> list[str]:
        """One banner per degraded mode in force, for every page (7.16 rule 6)."""
        try:
            banners = _list(self._ops().get("banners"))
        except ConflictError:
            return ["The scheduler isn't answering, so degraded modes can't be shown."]
        return [str(b) for b in banners]

    def system(self) -> SystemOverview:
        """Memory pressure, the thermal ladder, drives and the heartbeat, as last measured."""
        ops = self._ops()
        memory, thermal = _dict(ops.get("memory")), _dict(ops.get("thermal"))
        beat = _dict(ops.get("heartbeat"))
        raw_level = memory.get("level")
        valid_level = (
            raw_level
            if isinstance(raw_level, str) and raw_level in ("normal", "warning", "critical")
            else None
        )
        level = valid_level if valid_level else "normal"
        degraded = _dict(ops.get("degraded"))
        now = self._world.clock()
        summary = (
            StatusLabel(status="healthy", label="All clear")
            if not degraded
            else StatusLabel(status="attention", label=f"{len(degraded)} degraded")
        )
        pressure_map = {
            "normal": StatusLabel(status="healthy", label="Normal"),
            "warning": StatusLabel(status="attention", label="Warning"),
            "critical": StatusLabel(status="problem", label="Critical"),
        }
        pressure = (
            pressure_map[valid_level]
            if valid_level
            else StatusLabel(status="neutral", label=NOT_MEASURED)
        )
        state = str(thermal.get("state", "unknown"))
        step = str(thermal.get("step", "nominal"))
        return SystemOverview(
            summary=summary,
            machine="Mac mini M5 Pro · 64 GB",
            hardware=measured_hardware(ops),
            zones=[],
            pressure=pressure,
            pressure_level=level,  # type: ignore[arg-type]
            swap=_format_swap(memory.get("swap_gb")),
            tiles=[
                Metric(name="Heartbeat", value=_ago(beat.get("last_success"), now)),
                Metric(name="Degraded modes", value=str(len(degraded))),
            ],
            rows=[
                Row(
                    id=f"mode-{mode}",
                    title=mode.replace("_", " ").capitalize(),
                    meta="drill" if _dict(entry).get("drill") else "detected",
                    status=StatusLabel(status="attention", label="In force"),
                )
                for mode, entry in degraded.items()
            ],
            pool=self._pool_state(),
            lanes=[],
            cpu=CPU_CLASSES,
            thermal=Thermal(
                state=StatusLabel(
                    status=THERMAL_WORDS.get(state, "neutral"),  # type: ignore[arg-type]
                    label=state.capitalize(),
                ),
                step="No action" if step == "nominal" else f"{step.capitalize()} step taken",
                serious_minutes=int(thermal.get("serious_minutes_today", 0)),
                note="The watchdog checks every 20 seconds by default.",
            ),
            drives=[self._drive(_dict(d)) for d in _list(ops.get("drives"))],
            model_time=ModelTimeShare(
                share_pct=0,
                floor_pct=MODEL_TIME_FLOOR_PCT,
                status=StatusLabel(status="neutral", label=NOT_MEASURED),
                note="Measured from the ledger once engineering work runs (Phase 11).",
            ),
            health_check=None,
        )

    def _pool_state(self) -> PoolState:
        """The pool from the engine when Brain runs on one; otherwise flagged as unknown."""
        engine_pool = getattr(self._models_from, "pool_state", None)
        if callable(engine_pool):
            pool: PoolState = engine_pool()
            return pool
        return PoolState(mode="L", label=NOT_MEASURED, loaded=[], can_end=False, options=[])

    @staticmethod
    def _drive(drive: dict[str, Any]) -> DriveUse:
        used = float(str(drive.get("used_pct", 0)))
        status = (
            StatusLabel(status="healthy", label="OK")
            if used < DISK_THRESHOLDS[1]
            else StatusLabel(
                status="attention" if used < DISK_THRESHOLDS[3] else "problem",
                label=f"{used:.0f}% used",
            )
        )
        return DriveUse(
            id=str(drive.get("id")),
            name=str(drive.get("name")),
            used_pct=used,
            free_gb=float(str(drive.get("free_gb", 0))),
            size_gb=float(str(drive.get("size_gb", 0))),
            floor_gb=DEVELOPMENT_FLOOR_GB if drive.get("id") == "data" else None,
            thresholds=list(DISK_THRESHOLDS),
            next_action=next_disk_action(used),
            status=status,
        )

    def services(self) -> ServicesOverview:
        """Each service the watchdog looks after, with its state and restarts."""
        services = {k: _dict(v) for k, v in _dict(self._client.call("watchdog.services")).items()}
        rows = [
            ServiceRow(
                id=name,
                name=SERVICE_NAMES.get(name, name),
                meta=f"{entry.get('restarts_in_window', 0)} restarts in 10 min",
                status=STATE_WORDS.get(str(entry.get("state")), STATE_WORDS["not_loaded"]),
                log_lines=[],
                restartable=True,
            )
            for name, entry in services.items()
        ]
        running = sum(1 for r in rows if r.status.label == "Running")
        return ServicesOverview(
            summary=f"{running} of {len(rows)} running · checked by the watchdog",
            groups=[ServiceGroup(name="Platform services", services=rows)],
        )

    def backups(self) -> BackupsOverview:
        """The starter backup, its nightly job, restore drills, retention and the prune plan."""
        data = _dict(self._client.call("backups.overview"))
        starter, history = _dict(data.get("starter")), _dict(data.get("history"))
        two_drive = starter.get("mode") == "two-drive"
        mode = (
            StatusLabel(status="healthy", label="Two drives")
            if two_drive
            else StatusLabel(status="attention", label="Same disk")
        )
        drills = [_run_row(_dict(r)) for r in _list(history.get("restore-drill"))]
        last_drill = drills[0] if drills else None
        prunes = [_dict(r) for r in _list(history.get("pruning"))]
        plan = data.get("plan")
        offsite = super().backups().offsite
        return BackupsOverview(
            mode=mode,
            mode_note=(
                "Each drive backs the other up."
                if two_drive
                else "One repository on the internal SSD: it undoes deleted and bad files, not an "
                "SSD failure. A second drive fixes that."
            ),
            targets=[
                Row(
                    id="starter",
                    title="Starter backup (restic)",
                    meta=f"Last run {starter.get('time', 'never')} · "
                    f"restic {starter.get('restic', '?')}",
                    status=StatusLabel(
                        status="healthy" if starter.get("result") == "ok" else "attention",
                        label=str(starter.get("result", "no run yet")),
                    ),
                ),
                *[_run_row(_dict(r)) for r in _list(history.get("backup-check"))[:3]],
            ],
            drill=RestoreDrill(
                status=last_drill.status
                if last_drill and last_drill.status
                else StatusLabel(status="neutral", label="No drill yet"),
                detail=last_drill.meta if last_drill else "The first runs on the first Sunday.",
            ),
            drills=drills,
            restore_points=[],
            retention=[
                Row(id=f"rule-{i}", title=str(rule.get("name")), meta=str(rule.get("root")))
                for i, rule in enumerate(_dict(x) for x in _list(data.get("rules")))
            ],
            prune_plan=_plan(plan) if isinstance(plan, dict) else None,
            last_prune=str(prunes[0].get("detail")) if prunes else "Not run yet",
            offsite=offsite,
        )


def _run_row(run: dict[str, Any]) -> Row:
    outcome = str(run.get("outcome"))
    status = {
        "ok": StatusLabel(status="healthy", label="OK"),
        "failed": StatusLabel(status="problem", label="Failed"),
        "skipped": StatusLabel(status="attention", label="Skipped"),
        "running": StatusLabel(status="in_progress", label="Running"),
    }.get(outcome, StatusLabel(status="neutral", label=outcome))
    return Row(
        id=f"run-{run.get('id')}",
        title=str(run.get("started_at") or run.get("due_at")),
        meta=str(run.get("detail", "")),
        status=status,
    )


def _plan(plan: dict[str, Any]) -> PrunePlan:
    entries = [_dict(e) for e in _list(plan.get("entries"))]
    return PrunePlan(
        id=str(plan["id"]),
        created_at=datetime.fromisoformat(str(plan["created_at"])),
        removes=[
            Row(
                id=f"prune-{i}",
                title=str(e.get("path")),
                meta=f"{e.get('action')} · {e.get('rule')}",
            )
            for i, e in enumerate(entries)
        ],
        frees=str(plan.get("frees", "0 B")),
        keeps="Everything newer than its rule, and every backup snapshot.",
    )
