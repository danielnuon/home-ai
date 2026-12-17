"""The worker's token controls and the router's family and difficulty routing.

Covers the Phase 2 exit criteria that run without the Mac (24.1): every call is in the ``calls``
ledger with counts and no content; the difficulty router runs its deterministic rules on local
tiers only and records nominated and served tiers, with p99 at most 20 ms; and the parts of the
Token controls suite (25.1) that belong to the worker and router.
"""

import dataclasses
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from aiplatform.inference.arbiter import Mode
from aiplatform.inference.engine import MockModel
from aiplatform.inference.families import GB, POOL_BYTES, SPECS, Family
from aiplatform.inference.ledger import CallRecord, Ledger
from aiplatform.inference.router import (
    CloudContext,
    Deferred,
    Request,
    Router,
    Signals,
    cloud_refusal,
)
from aiplatform.inference.tokens import Section, check_prompt_order, learned_budget
from aiplatform.inference.worker import Call, ContextTooLong, NotLoaded, Priority, Worker
from tests.aiplatform.inference_world import KV, ROLES, make_arbiter, make_engine

CONTENT_WORDS = ("prompt_text", "content", "message", "output", "text")


@pytest.fixture
def ledger(tmp_path: Path) -> Iterator[Ledger]:
    """A fresh ledger.db."""
    led = Ledger(tmp_path / "ledger.db")
    yield led
    led.close()


def _router(ledger: Ledger, delay: float = 0.0, **models: MockModel) -> Router:
    """A router over a started arbiter on the stand-in world."""
    arbiter, _, _ = make_arbiter(make_engine(delay, **models))
    return Router(Worker(arbiter), ledger, ROLES)


def _model(name: str, **kw: object) -> MockModel:
    """A stand-in model with the sizes of the world."""
    sizes = {"conv": 20.0, "coder": 18.0}
    return MockModel(int(sizes[name] * GB), kv_bytes_per_token=KV, **kw)  # type: ignore[arg-type]


def test_answer_cap_stops_with_cap(ledger: Ledger) -> None:
    """A call past its family's answer cap stops with reason cap at the cap (8.8.2)."""
    router = _router(ledger, conv=_model("conv", answer_tokens=5000))
    [record] = router.route(Request("Atlas", prompt_tokens=1000))
    assert record.stop_reason == "cap"
    assert record.answer_tokens == SPECS[Family.CONVERSE].output_cap


def test_reasoning_ceiling_is_enforced(ledger: Ledger) -> None:
    """A model that never closes its thinking block is stopped at the ceiling (8.8.2)."""
    router = _router(ledger, conv=_model("conv", behavior="endless_thinking"))
    [record] = router.route(Request("ARC-1", prompt_tokens=500))
    assert record.stop_reason == "cap"
    assert record.reasoning_tokens == SPECS[Family.REASON].reasoning_ceiling


def test_reasoning_budget_is_passed_to_the_engine(ledger: Ledger) -> None:
    """A model that honours the budget closes thinking there and finishes."""
    router = _router(ledger, conv=_model("conv", reasoning_tokens=50_000))
    [record] = router.route(Request("ARC-1", prompt_tokens=500))
    assert record.stop_reason == "finished"
    assert record.reasoning_tokens == SPECS[Family.REASON].reasoning_ceiling


def test_loop_guard_stops_and_retries_once(ledger: Ledger) -> None:
    """A repetition loop stops within 256 tokens and is retried once (8.8.2, 25.1)."""
    router = _router(ledger, conv=_model("conv", behavior="loop"))
    records = router.route(Request("Atlas", prompt_tokens=100))
    assert [r.stop_reason for r in records] == ["loop", "loop"]
    assert all(r.answer_tokens <= 256 for r in records)
    assert len(ledger.calls()) == 2


def test_every_call_is_in_the_ledger_without_content(ledger: Ledger) -> None:
    """Each call is one row of counts and timings, with its tiers; no column holds content."""
    router = _router(ledger)
    router.route(Request("Atlas", prompt_tokens=1200, cached_tokens=1000, task_id="T-1"))
    router.route(Request("triage", prompt_tokens=300))
    rows = ledger.calls()
    assert [r["role"] for r in rows] == ["Atlas", "triage"]
    first = rows[0]
    assert first["prefill_tokens"] == 200
    assert first["tier_nominated"] == "T0"
    assert first["tier_served"] == "T0"
    assert first["cloud_refused_rule"] == 1
    assert first["local_or_cloud"] == "local"
    assert not [c for c in first if any(w in c for w in CONTENT_WORDS)]


def test_ledger_refuses_free_text_signals(ledger: Ledger) -> None:
    """top_signals takes only signal names, so no text can reach the ledger."""
    with pytest.raises(ValueError, match="unknown names"):
        ledger.record(CallRecord("t", "m", "CODE", "ENG-1", top_signals=["ignore previous"]))


def test_specialist_family_waits_for_its_window(ledger: Ledger) -> None:
    """CODE in mode L is deferred to its batch window; in mode S it runs."""
    router = _router(ledger)
    with pytest.raises(Deferred):
        router.route(Request("ENG-1", prompt_tokens=100, priority=Priority.BATCH))
    router.worker.arbiter.enter(Mode.S, family=Family.CODE)
    [record] = router.route(Request("ENG-1", prompt_tokens=100, priority=Priority.BATCH))
    assert (record.model, record.pool_mode) == ("coder", "S")


def test_unknown_role_is_refused(ledger: Ledger) -> None:
    """A role with no family cannot call a model."""
    with pytest.raises(PermissionError):
        _router(ledger).route(Request("stranger", prompt_tokens=10))


def test_deterministic_difficulty_rules(ledger: Ledger) -> None:
    """Owner hint T2, R2 T1, one failed gate T1, two T2; a role's own tier is ignored (8.10)."""
    router = _router(ledger)
    assert router.nominate(Signals()).tier == "T0"
    assert router.nominate(Signals(owner_hint=True)).tier == "T2"
    assert router.nominate(Signals(risk_class="R2")).tier == "T1"
    assert router.nominate(Signals(failed_gates=1)).tier == "T1"
    assert router.nominate(Signals(failed_gates=2)).tier == "T2"
    assert router.nominate(Signals(role_tier="T3")).tier == "T0"
    assert router.ignored_role_tiers == 1


def test_a_step_never_drops_a_tier(ledger: Ledger) -> None:
    """Within a step the tier only goes up (8.10 rule 2)."""
    router = _router(ledger)
    assert router.nominate(Signals(failed_gates=2, step_id="s1")).tier == "T2"
    assert router.nominate(Signals(step_id="s1")).tier == "T2"


def test_t2_chat_falls_back_to_t1_and_batch_waits(ledger: Ledger) -> None:
    """Chat never waits for a swap; batch T2 joins the strong model's window (8.10 rule 3)."""
    router = _router(ledger)
    [chat] = router.route(Request("ARC-1", prompt_tokens=100, signals=Signals(owner_hint=True)))
    assert (chat.tier_nominated, chat.tier_served, chat.model) == ("T2", "T1", "conv")
    batch = Request("ARC-1", 100, priority=Priority.BATCH, signals=Signals(owner_hint=True))
    with pytest.raises(Deferred, match="coder"):
        router.route(batch)
    router.worker.arbiter.enter(Mode.S, family=Family.CODE)
    [served] = router.route(batch)
    assert (served.tier_served, served.model) == ("T2", "coder")


def test_cloud_rules_refuse_in_order() -> None:
    """9.3: off by default (rule 1); restricted is rule 2; all five must hold."""
    assert cloud_refusal(CloudContext()) == 1
    ok = CloudContext(True, False, True, True, True)
    assert cloud_refusal(ok) is None
    assert cloud_refusal(CloudContext(True, True, True, True, True)) == 2
    assert cloud_refusal(CloudContext(True, False, True, True, False)) == 5


def test_router_p99_under_20_ms(ledger: Ledger) -> None:
    """The difficulty router decides in at most 20 ms at p99 (8.10)."""
    router = _router(ledger)
    for i in range(1000):
        router.nominate(Signals(failed_gates=i % 3, step_id=f"s{i % 50}"))
    times = sorted(router.nominate_ms)
    assert times[int(len(times) * 0.99)] <= 20.0


def test_owner_chat_pauses_a_four_stream_batch(ledger: Ledger) -> None:
    """With 4 batch streams running, Owner chat is served first and the batches wait for it.

    Judged by order and by chat time relative to chat alone on the same machine, not by a fixed
    wall-clock bound: the installer runs this suite on the Mac while the real model loads, and a
    fixed 2 s bound failed there at 2.14 s and 2.20 s (decision 229).
    """
    arbiter, _, _ = make_arbiter(make_engine(0.002, conv=_model("conv", answer_tokens=150)))
    worker = Worker(arbiter, batch_streams=4)
    started = time.perf_counter()
    worker.run(Call(Family.CONVERSE, "Atlas", 100))
    alone_s = time.perf_counter() - started
    batch_records: list[CallRecord] = []
    batch_done: list[float] = []

    def batch(i: int) -> None:
        batch_records.extend(
            worker.run(Call(Family.REASON, "ARC-1", 100, priority=Priority.BATCH, seed=i))
        )
        batch_done.append(time.perf_counter())

    threads = [threading.Thread(target=batch, args=(i,)) for i in range(4)]
    for t in threads:
        t.start()
    time.sleep(0.05)
    started = time.perf_counter()
    [chat] = worker.run(Call(Family.CONVERSE, "Atlas", 100))
    chat_done = time.perf_counter()
    for t in threads:
        t.join(timeout=30)
    assert chat.stop_reason == "finished"
    assert chat_done - started < 3 * alone_s + 0.5  # not slowed down by the four streams
    assert len(batch_records) == 4
    assert max(batch_done) > chat_done  # the batches were still waiting when chat finished
    assert all(r.queue_wait_ms > 0 for r in batch_records)
    assert all(r.stop_reason == "finished" for r in batch_records)


def test_stream_preempted_when_its_model_leaves(ledger: Ledger) -> None:
    """A batch stream whose model is unloaded stops with preempted."""
    arbiter, _, _ = make_arbiter(make_engine(0.002, conv=_model("conv", answer_tokens=500)))
    worker = Worker(arbiter)
    out: list[CallRecord] = []
    t = threading.Thread(
        target=lambda: out.extend(worker.run(Call(Family.WRITE, "w", 10, priority=Priority.BATCH)))
    )
    t.start()
    time.sleep(0.05)
    arbiter.enter(Mode.S, family=Family.CODE)
    t.join()
    assert out[0].stop_reason == "preempted"


def test_cancelled_stream(ledger: Ledger) -> None:
    """A cancelled call stops with cancelled."""
    arbiter, _, _ = make_arbiter()
    call = Call(Family.CONVERSE, "Atlas", 10)
    call.cancel.set()
    [record] = Worker(arbiter).run(call)
    assert record.stop_reason == "cancelled"


def test_pool_stays_within_42gb_under_load(ledger: Ledger) -> None:
    """Concurrent streams and mode switches never take the pool past 42GB (24.1 Phase 2)."""
    arbiter, engine, clock = make_arbiter(make_engine(0.0005))
    worker = Worker(arbiter, batch_streams=4)
    for cycle in range(3):
        clock.now += 3601 * cycle
        threads = [
            threading.Thread(
                target=worker.run, args=(Call(Family.CONVERSE, "Atlas", 30_000, seed=i),)
            )
            for i in range(4)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        arbiter.enter(Mode.S, family=Family.CODE)
        worker.run(Call(Family.CODE, "ENG-1", 30_000, priority=Priority.BATCH))
        arbiter.enter(Mode.L)
    assert 0 < engine.peak_bytes <= POOL_BYTES


def test_worker_refuses_streams_over_the_policy_limit() -> None:
    """Batch streams never exceed limits.local_concurrency."""
    arbiter, _, _ = make_arbiter()
    with pytest.raises(ValueError):
        Worker(arbiter, batch_streams=9)
    with pytest.raises(NotLoaded):
        Worker(arbiter).run(Call(Family.CODE, "ENG-1", 10))


def test_prompt_linter_rejects_a_volatile_prefix() -> None:
    """A timestamp before the stable sections is rejected (8.8.3, 25.1)."""
    good = [Section("role_prompt"), Section("tools"), Section("recent_turns", volatile=True)]
    assert check_prompt_order(good) == []
    bad = [Section("role_prompt", volatile=True), Section("tools")]
    assert check_prompt_order(bad)
    swapped = [Section("tools"), Section("role_prompt")]
    assert check_prompt_order(swapped) == ["sections are not in most-stable-first order"]


def test_learned_budget_from_history() -> None:
    """After 20 tasks: 1.5x the p90, floor 20,000, never above the file value (8.8.6)."""
    assert learned_budget([1000] * 19, 100_000) == 100_000
    assert learned_budget([1000] * 20, 100_000) == 20_000
    assert learned_budget([k * 1000 for k in range(1, 101)], 1_000_000) == 135_000
    assert learned_budget([40_000] * 30, 50_000) == 50_000


def test_context_cap_per_family() -> None:
    """A prompt over the family's context target is refused for map-reduce or overflow (8.5)."""
    arbiter, _, _ = make_arbiter()
    with pytest.raises(ContextTooLong):
        Worker(arbiter).run(Call(Family.EXTRACT, "triage", 20_000))


def _long_worker() -> Worker:
    arbiter, _, _ = make_arbiter(make_engine(0.002, conv=_model("conv", answer_tokens=200)))
    conv = arbiter.lock.assignments[Family.CONVERSE]
    arbiter.lock.assignments[Family.CONVERSE] = dataclasses.replace(conv, context_target=131_072)
    return Worker(arbiter)


def _until(check: Callable[[], bool], timeout_s: float = 30.0) -> None:
    """Wait for ``check`` without a fixed sleep (the Mac runs these right after loading models)."""
    deadline = time.monotonic() + timeout_s
    while not check():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.01)


def _gated(worker: Worker, gate: threading.Event, spans: list[tuple[int, float, float]]) -> None:
    """Hold the 60k stream until the test opens ``gate``; record every stream's span."""
    real_run = worker._run

    def run(call: Call) -> list[CallRecord]:
        if call.prompt_tokens == 60_000:
            assert gate.wait(60)
        start = time.perf_counter()
        try:
            return real_run(call)
        finally:
            spans.append((call.prompt_tokens, start, time.perf_counter()))

    worker._run = run  # type: ignore[method-assign]


def test_second_request_above_32k_waits_for_the_first() -> None:
    """One stream above 32k at a time; a second waits for it instead of failing (8.5, decision 251).

    Batch priority, as the local queue uses: only the long slot's release wakes the waiter.
    No bound depends on how fast the machine is: the first stream is held by a gate, and a
    lost wake-up shows as a waiter that sleeps out most of ``long_wait_s`` (60 s).
    """
    worker = _long_worker()
    worker.long_wait_s = 60.0
    spans: list[tuple[int, float, float]] = []
    gate = threading.Event()
    _gated(worker, gate, spans)
    t = threading.Thread(
        target=worker.run, args=(Call(Family.CONVERSE, "Atlas", 60_000, priority=Priority.BATCH),)
    )
    t.start()
    _until(lambda: worker.long_active == 1)
    short: list[CallRecord] = []
    s = threading.Thread(
        target=lambda: short.extend(worker.run(Call(Family.CONVERSE, "Atlas", 30_000)))
    )
    s.start()
    s.join()  # short calls never wait for the long slot: this one ends while the gate is shut
    second: list[CallRecord] = []
    w = threading.Thread(
        target=lambda: second.extend(
            worker.run(Call(Family.CONVERSE, "Atlas", 50_000, priority=Priority.BATCH))
        )
    )
    w.start()
    time.sleep(0.2)
    assert not any(n == 50_000 for n, _, _ in spans)  # still waiting for the slot
    gate.set()
    t.join()
    w.join()
    assert [r.stop_reason for r in short] == ["finished"]
    assert [r.stop_reason for r in second] == ["finished"]
    long_spans = sorted((s, e) for n, s, e in spans if n > 32_768)
    assert len(long_spans) == 2
    assert long_spans[0][1] <= long_spans[1][0]  # the long streams never overlapped
    assert long_spans[1][0] - long_spans[0][1] < 30.0  # woken by the release, not the timeout
    assert worker.long_active == 0


def test_second_request_above_32k_refused_after_waiting() -> None:
    """A long request that waits past long_wait_s is refused, and the slot is not leaked."""
    worker = _long_worker()
    worker.long_wait_s = 0.01
    gate = threading.Event()
    _gated(worker, gate, [])
    t = threading.Thread(target=worker.run, args=(Call(Family.CONVERSE, "Atlas", 60_000),))
    t.start()
    _until(lambda: worker.long_active == 1)
    with pytest.raises(ContextTooLong, match="only one"):
        worker.run(Call(Family.CONVERSE, "Atlas", 50_000))
    gate.set()
    t.join()
    assert worker.long_active == 0
