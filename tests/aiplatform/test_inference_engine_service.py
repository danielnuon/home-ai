"""The real engine path: mlx-lm adapter, worker service, client and lead words (R-28, R-42).

MLX runs only on the Mac, so the adapter is tested here against a stand-in for ``mlx.core`` and
``mlx_lm`` that behaves as mlx-lm 0.32.2 does (each token fed through the model before it is handed
out, the end-of-turn one last), and the service and client against a scripted engine over real
loopback HTTP. ``python -m aiplatform.pipeline_engine.smoke`` repeats the end-to-end part on the
Mac with the real model (installer, Phase 2).
"""

import json
import threading
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from aiplatform.inference import lock as lockfile
from aiplatform.inference.arbiter import Arbiter
from aiplatform.inference.client import RemoteWorker
from aiplatform.inference.engine import EngineRequest, MockEngine, MockModel, Token
from aiplatform.inference.families import GB, Family
from aiplatform.inference.ledger import Ledger
from aiplatform.inference.mlx_engine import MlxLmEngine
from aiplatform.inference.router import Payload, Request, Router
from aiplatform.inference.seed import MissingModel, seed
from aiplatform.inference.service import WorkerService, serve
from aiplatform.inference.worker import (
    Call,
    ContextTooLong,
    EngineFailed,
    EngineUnavailable,
    Worker,
)
from aiplatform.pipeline_engine.engine_model import (
    EngineModel,
    messages_for,
    parse_reply,
    tool_definitions,
    visible,
)
from aiplatform.pipeline_engine.lead_loop import LoopSettings, TurnRequest
from aiplatform.pipeline_engine.model import Prompt
from aiplatform.pipeline_engine.standin import (
    LEAD_ROLES,
    Core,
    StandInOptions,
    assemble,
    standin_lock,
    standin_policy_path,
)

TOKEN = "t" * 40
ROOT = Path(__file__).resolve().parents[2]

# --- a stand-in for mlx.core and mlx_lm -----------------------------------------------------


class FakeCache:
    """A KV cache that remembers the tokens fed through it."""

    def __init__(self, trimmable: bool) -> None:
        """An empty cache."""
        self.fed: list[int] = []
        self.trimmable = trimmable


class FakeTokenizer:
    """Characters are tokens; the chat template is a plain rendering."""

    eos = 0

    def apply_chat_template(self, messages: list[dict[str, Any]], **kw: Any) -> Any:
        """The chat as text, or as one token per character."""
        text = "".join(f"<{m['role']}>{m.get('content', '')}<end>" for m in messages)
        if kw.get("tools"):
            text = "T" + text
        text += "<assistant>" + ("<think>" if kw.get("enable_thinking") else "")
        return text if kw.get("tokenize") is False else [ord(c) for c in text]


@dataclass
class FakeLm:
    """mlx-lm's calls: the reply is scripted, and each step feeds its token first."""

    reply: str = "Hi there."
    trimmable: bool = True
    copyable: bool = True
    prompts: list[list[int]] = field(default_factory=list)
    prefilled: list[list[int]] = field(default_factory=list)

    def load(self, path: str) -> tuple[str, FakeTokenizer]:
        """A model handle and its tokenizer."""
        return path, FakeTokenizer()

    def make_sampler(self, temp: float, **_kwargs: Any) -> float:
        """The temperature stands for the sampler."""
        return temp

    def make_prompt_cache(self, model: Any) -> list[FakeCache]:
        """A fresh cache."""
        return [FakeCache(self.trimmable)]

    def prefill(self, model: Any, cache: list[FakeCache], tokens: list[int]) -> None:
        """Feed ``tokens`` into the cache, noting them."""
        self.prefilled.append(list(tokens))
        cache[0].fed += tokens

    def copy_cache(self, cache: list[FakeCache]) -> list[FakeCache] | None:
        """A separate copy, or None for a cache that cannot be copied."""
        if not self.copyable:
            return None
        new = FakeCache(cache[0].trimmable)
        new.fed = list(cache[0].fed)
        return [new]

    def stream_generate(self, model: Any, tok: Any, prompt: list[int],
                        **kw: Any) -> Iterator[Any]:  # fmt: skip
        """Feed the prompt, then each word, then end of turn, yielding each after feeding it."""
        max_tokens, prompt_cache = kw["max_tokens"], kw["prompt_cache"]
        self.prompts.append(list(prompt))
        prompt_cache[0].fed += prompt
        pieces = [*self.reply.split(" ")]
        for i, piece in enumerate(pieces[:max_tokens]):
            text = piece if i == 0 else " " + piece
            prompt_cache[0].fed.append(1000 + i)
            yield SimpleNamespace(text=text, token=1000 + i, prompt_tokens=len(prompt),
                                  prompt_tps=1000.0, finish_reason=None)  # fmt: skip
        prompt_cache[0].fed.append(FakeTokenizer.eos)
        yield SimpleNamespace(text="", token=FakeTokenizer.eos, prompt_tokens=len(prompt),
                              prompt_tps=1000.0, finish_reason="stop")  # fmt: skip


def fake_mx() -> Any:
    """The few ``mlx.core`` calls the engine makes."""
    memory = {"active": 0}
    return SimpleNamespace(
        device_info=lambda: {"max_recommended_working_set_size": 51 * GB},
        set_memory_limit=lambda n: None,
        set_cache_limit=lambda n: None,
        get_active_memory=lambda: memory["active"],
        clear_cache=lambda: None,
        random=SimpleNamespace(seed=lambda s: None),
    )


def chat(engine: MlxLmEngine, messages: list[dict[str, Any]], key: str = "s1",
         think: bool = False) -> list[Token]:  # fmt: skip
    """One generation, collected."""
    req = EngineRequest(0, messages=tuple(messages), max_tokens=64, cache_key=key, think=think)
    return list(engine.generate("m", req))


def test_mlx_engine_streams_words_with_measured_prefill() -> None:
    """The first token carries the prefill; the stream ends with end of sequence."""
    lm = FakeLm()
    engine = MlxLmEngine({"m": "/models/m"}, mlx=fake_mx(), mlx_lm=lm)
    engine.load("m", GB)
    assert engine.gpu_working_set_bytes() == 51 * GB
    tokens = chat(engine, [{"role": "user", "content": "hello"}])
    assert "".join(t.text for t in tokens) == "Hi there."
    assert tokens[0].prompt_tokens > 0 and tokens[0].prefill_ms > 0
    assert tokens[-1].eos and not any(t.reasoning for t in tokens)
    engine.unload("m")
    with pytest.raises(RuntimeError):
        chat(engine, [{"role": "user", "content": "hello"}])


def test_mlx_engine_marks_thinking_when_the_template_opens_it() -> None:
    """Words before ``</think>`` count as reasoning, so the worker's budget applies to them."""
    lm = FakeLm(reply="plan it </think> Done.")
    engine = MlxLmEngine({"m": "/m"}, mlx=fake_mx(), mlx_lm=lm)
    engine.load("m", GB)
    tokens = chat(engine, [{"role": "user", "content": "hi"}], think=True)
    assert [t.reasoning for t in tokens[:2]] == [True, True]
    assert "".join(t.text for t in tokens if not t.reasoning).strip() == "Done."


@pytest.mark.parametrize("trimmable", [True, False])
def test_prompt_cache_prefills_only_what_is_new(trimmable: bool) -> None:
    """The next turn reuses the copy taken at the end of the last prompt, trimmable or not."""
    lm = FakeLm(trimmable=trimmable)
    engine = MlxLmEngine({"m": "/m"}, mlx=fake_mx(), mlx_lm=lm)
    engine.load("m", GB)
    first = [{"role": "user", "content": "hello"}]
    assert chat(engine, first)[0].cached_tokens == 0
    head = FakeTokenizer().apply_chat_template(first)[:-1]
    kept = engine.models["m"].caches["s1"]
    assert kept.tokens == kept.cache[0].fed == head  # the copy holds no generated tokens
    second = [
        *first,
        {"role": "assistant", "content": "Hi there."},
        {"role": "user", "content": "x"},
    ]
    tokens = chat(engine, second)
    full = FakeTokenizer().apply_chat_template(second)
    assert tokens[0].cached_tokens == len(head)  # reported, so the ledger shows the reuse
    assert tokens[0].prompt_tokens == len(full)
    assert lm.prefilled[-1] == full[len(head) : -1]  # only the new part is prefilled
    assert lm.prompts[-1] == full[-1:]  # mlx-lm starts from the last prompt token
    kept = engine.models["m"].caches["s1"]
    assert kept.tokens == kept.cache[0].fed == full[:-1]


def test_prompt_cache_starts_afresh_when_the_prompt_changes() -> None:
    """An edited earlier turn is not a prefix of the old prompt, so all of it is prefilled."""
    lm = FakeLm()
    engine = MlxLmEngine({"m": "/m"}, mlx=fake_mx(), mlx_lm=lm)
    engine.load("m", GB)
    chat(engine, [{"role": "user", "content": "hello"}])
    edited = [{"role": "user", "content": "help"}]
    assert chat(engine, edited)[0].cached_tokens == 0
    assert lm.prefilled[-1] == FakeTokenizer().apply_chat_template(edited)[:-1]


def test_sessions_keep_separate_caches_and_uncopyable_caches_are_not_kept() -> None:
    """Two sessions do not overwrite each other; a cache that cannot be copied is not kept."""
    lm = FakeLm()
    engine = MlxLmEngine({"m": "/m"}, mlx=fake_mx(), mlx_lm=lm)
    engine.load("m", GB)
    chat(engine, [{"role": "user", "content": "one"}], key="a")
    chat(engine, [{"role": "user", "content": "two"}], key="b")
    assert set(engine.models["m"].caches) == {"a", "b"}
    lm.copyable = False
    chat(engine, [{"role": "user", "content": "three"}], key="c")
    assert "c" not in engine.models["m"].caches
    chat(engine, [{"role": "user", "content": "four"}], key="")
    assert set(engine.models["m"].caches) == {"a", "b"}


class ThreadLm(FakeLm):
    """FakeLm that notes which thread each MLX call runs on."""

    def __init__(self) -> None:
        """No threads seen yet."""
        super().__init__()
        self.threads: set[str] = set()

    def _note(self) -> None:
        self.threads.add(threading.current_thread().name)

    def load(self, path: str) -> tuple[str, FakeTokenizer]:
        """Noted, then loaded."""
        self._note()
        return super().load(path)

    def make_prompt_cache(self, model: Any) -> list[FakeCache]:
        """Noted, then made."""
        self._note()
        return super().make_prompt_cache(model)

    def stream_generate(self, model: Any, tok: Any, prompt: list[int],
                        **kw: Any) -> Iterator[Any]:  # fmt: skip
        """Each step noted as it runs."""
        for step in super().stream_generate(model, tok, prompt, **kw):
            self._note()
            yield step


def test_every_mlx_call_runs_on_one_thread() -> None:
    """MLX streams are per thread, so turns served on different threads share the MLX thread."""
    lm = ThreadLm()
    engine = MlxLmEngine({"m": "/m"}, mlx=fake_mx(), mlx_lm=lm)
    engine.load("m", GB)
    first = [{"role": "user", "content": "hello"}]
    second = [
        *first,
        {"role": "assistant", "content": "Hi there."},
        {"role": "user", "content": "x"},
    ]
    for messages in (first, second):
        worker = threading.Thread(target=chat, args=(engine, messages), name="request")
        worker.start()
        worker.join()
    abandoned = engine.generate("m", EngineRequest(0, messages=tuple(first), cache_key="s2"))
    next(abandoned)
    abandoned.close()
    assert len(lm.threads) == 1 and next(iter(lm.threads)).startswith("mlx")
    assert "request" not in lm.threads


# --- the worker service and its client ------------------------------------------------------


class ScriptEngine(MockEngine):
    """A mock engine that answers with words from the chat: a tool call when one is asked for."""

    def generate(self, model: str, request: EngineRequest) -> Iterator[Token]:
        """The scripted answer, a word at a time; the first word carries a measured prefill."""
        if model not in self.loaded:
            raise RuntimeError(f"{model} is not loaded")
        last = request.messages[-1] if request.messages else {"role": "user", "content": ""}
        if "boom" in str(last.get("content", "")):
            raise RuntimeError("There is no Stream(gpu, 7) in current thread.")
        if last["role"] == "tool":
            text = f"Here is what I found: {last['content']}"
        elif "threads" in str(last.get("content", "")):
            text = (
                'Let me check. <tool_call>\n{"name": "work.status", "arguments": {}}\n</tool_call>'
            )
        else:
            text = "Hello from the local model, nice to meet you."
        for i, word in enumerate(text.split(" ")):
            yield self._tick(Token(word if i == 0 else " " + word, prompt_tokens=7 if i == 0 else 0,
                                   prefill_ms=1.5 if i == 0 else 0.0,
                                   cached_tokens=3 if i == 0 else 0))  # fmt: skip
        yield Token("", eos=True)


def script_worker(delay: float = 0.0) -> Worker:
    """A worker in mode L on the scripted engine."""
    engine = ScriptEngine(
        {
            n: MockModel(int(s * GB))
            for n, s in (
                ("standin-converse", 20),
                ("standin-embed", 0.5),
                ("standin-coder", 18),
                ("standin-vision", 15),
                ("standin-fallback", 5),
            )
        },
        token_delay_s=delay,
    )
    arbiter = Arbiter(standin_lock(), engine)
    arbiter.start()
    return Worker(arbiter)


@pytest.fixture
def served() -> Iterator[tuple[RemoteWorker, WorkerService]]:
    """The service on a free loopback port, and a client for it."""
    service = WorkerService(script_worker(delay=0.01), TOKEN)
    server = serve(service, port=0)
    client = RemoteWorker(standin_lock(), TOKEN, port=server.server_address[1], timeout_s=10)
    yield client, service
    server.shutdown()


def call(text: str, **kw: Any) -> Call:
    """A CONVERSE call with one user message."""
    return Call(Family.CONVERSE, "Atlas", 10, messages=({"role": "user", "content": text},), **kw)


def test_service_streams_tokens_and_returns_records(served: Any) -> None:
    """Words arrive through on_token; the records carry counts and the measured prefill."""
    client, _ = served
    seen: list[str] = []
    records = client.run(call("hi", on_token=lambda t, a: seen.append(t.text)))
    assert "".join(seen) == "Hello from the local model, nice to meet you."
    assert records[0].stop_reason == "finished"
    assert records[0].prompt_tokens == 7 and records[0].prefill_ms == 1.5
    assert records[0].cached_tokens == 3 and records[0].prefill_tokens == 4
    assert client.status()["loaded"] == ["standin-converse", "standin-embed"]
    assert client.arbiter.mode.value == "L"


def test_service_refuses_a_wrong_token(served: Any) -> None:
    """Every call but /health needs the bearer token."""
    client, _ = served
    stranger = RemoteWorker(standin_lock(), "x" * 40, port=client.port)
    with pytest.raises(EngineUnavailable):
        stranger.run(call("hi"))
    with pytest.raises(EngineUnavailable):
        stranger.status()


def test_stop_cancels_on_the_service_and_the_ledger_has_it(served: Any) -> None:
    """The Owner's Stop ends the stream at the next token; the record says cancelled."""
    client, service = served
    cancel = threading.Event()

    def sink(token: Token, attempt: int) -> None:
        cancel.set()

    records = client.run(call("hi", on_token=sink, cancel=cancel))
    assert records[-1].stop_reason == "cancelled"
    assert records[-1].answer_tokens < 9
    assert service.running == {}


def test_context_too_long_and_unavailable_are_reported(served: Any) -> None:
    """The worker's refusal comes back as the same exception; a dead service as unavailable."""
    client, _ = served
    with pytest.raises(ContextTooLong):
        client.run(
            Call(Family.CONVERSE, "Atlas", 10**6, messages=({"role": "user", "content": "x"},))
        )
    gone = RemoteWorker(standin_lock(), TOKEN, port=1)
    with pytest.raises(EngineUnavailable):
        gone.run(call("hi"))
    with pytest.raises(EngineFailed, match="RuntimeError: There is no Stream"):
        client.run(call("boom"))
    assert gone.arbiter.state.loaded == set()


# --- real lead words ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "tool", "args"),
    [
        ('<tool_call>\n{"name": "work.status", "arguments": {}}\n</tool_call>', "work.status", {}),
        (
            "<tool_call><function=directory.search><parameter=query>\nAtlas\n</parameter></function>"
            "</tool_call>",
            "directory.search",
            {"query": "Atlas"},
        ),
        ('```json\n{"name": "cost.status", "arguments": "{}"}\n```', "cost.status", {}),
        ('Sure. {"name": "x"} is a name.', None, {}),
        ("Plain words.", None, {}),
    ],
)
def test_tool_calls_are_parsed_from_each_template_form(text: str, tool: str | None,
                                                       args: dict[str, Any]) -> None:  # fmt: skip
    """JSON and XML ``<tool_call>`` blocks and a bare JSON reply; prose stays prose."""
    reply = parse_reply(text)
    assert reply.tool == tool
    if tool:
        assert reply.args == args
    else:
        assert reply.text == text.strip()


def test_xml_tool_call_value_may_hold_tool_call_tags() -> None:
    """A parameter value containing ``<tool_call>...</tool_call>`` stays whole (A1 run 3)."""
    command = "cat <<'EOF' >> t.py\ntext = '<tool_call>{\"name\": \"bash\"}</tool_call>'\nEOF"
    text = (
        f"Adding tests.\n<tool_call>\n<function=bash>\n<parameter=command>\n{command}\n"
        "</parameter>\n</function>\n</tool_call>"
    )
    reply = parse_reply(text)
    assert reply.tool == "bash"
    assert reply.args == {"command": command}


def test_streamed_words_hold_back_tool_markup() -> None:
    """Markup, and a tail that may become markup, never reach the Owner."""
    assert visible("Let me check. <tool_call>{") == "Let me check. "
    assert visible("Let me check <tool") == "Let me check "
    assert visible("a < b") == "a < b"


def test_messages_carry_summary_turns_and_tool_results() -> None:
    """Most stable first: system with the summary, the turns, then this turn's tool steps."""
    prompt = Prompt("Atlas", "s", "You are Atlas.", ["work.status", "nope"], summary="earlier",
                    recent_turns=[("owner", "hi"), ("lead", "hello"), ("owner", "threads?")],
                    tool_results=[("work.status", '{"counts": {}}')], tool_args=[{}])  # fmt: skip
    messages = messages_for(prompt)
    assert messages[0]["role"] == "system" and "earlier" in messages[0]["content"]
    assert [m["role"] for m in messages[1:]] == ["user", "assistant", "user", "assistant", "tool"]
    assert messages[4]["tool_calls"][0]["function"]["name"] == "work.status"
    assert [t["function"]["name"] for t in tool_definitions(prompt.tools)] == ["work.status"]


@pytest.fixture
def local(tmp_path: Path) -> Iterator[Any]:
    """The lead loop on EngineModel over the service, as Brain builds it on the Mac."""
    service = WorkerService(script_worker(), TOKEN)
    server = serve(service, port=0)
    client = RemoteWorker(standin_lock(), TOKEN, port=server.server_address[1], timeout_s=10)
    ledger = Ledger(tmp_path / "ledger.db")
    router = Router(client, ledger, LEAD_ROLES)
    model = EngineModel(router)
    opts = StandInOptions(db_path=str(tmp_path / "tasks.db"), settings=LoopSettings())
    parts = assemble(Core(router, ledger, model, model, standin_policy_path(), "mlx-lm"), opts)
    yield parts
    parts.loop.close()
    server.shutdown()


def test_chat_turn_runs_on_the_engine_with_a_tool_call(local: Any) -> None:
    """A question that needs a tool: the call runs through the tool server, then the answer."""
    thread_id = local.store.open_thread("atlas", "Open threads?")
    reply = local.loop.run(TurnRequest(thread_id, "Which threads are open?"))
    assert reply.state == "done"
    assert reply.text.startswith("Here is what I found:") and "<tool_call>" not in reply.text
    calls = local.ledger.calls()
    assert len(calls) == 2 and {c["model"] for c in calls} == {"standin-converse"}
    assert any(e.get("tool") == "work.status" for e in local.audit.events)


def test_chat_turn_streams_plain_words(local: Any) -> None:
    """A plain question is answered in the model's words, saved in tasks.db."""
    seen: list[str] = []
    local.loop.listeners.append(lambda turn: seen.append(turn.state))
    thread_id = local.store.open_thread("atlas", "Hello")
    reply = local.loop.run(TurnRequest(thread_id, "Hello"))
    assert reply.text == "Hello from the local model, nice to meet you."
    assert seen[-1] == "done"


def test_unavailable_worker_is_explained_in_the_reply(tmp_path: Path) -> None:
    """With the worker down, the reply says so instead of failing the turn."""
    client = RemoteWorker(standin_lock(), TOKEN, port=1)
    ledger = Ledger(":memory:")
    router = Router(client, ledger, LEAD_ROLES)
    model = EngineModel(router)
    parts = assemble(Core(router, ledger, model, model, standin_policy_path(), "mlx-lm"),
                     StandInOptions())  # fmt: skip
    thread_id = parts.store.open_thread("atlas", "hi")
    reply = parts.loop.run(TurnRequest(thread_id, "hi"))
    assert "isn't answering" in reply.text and reply.state == "done"
    parts.loop.close()


def test_engine_error_is_explained_apart_from_unavailable(local: Any) -> None:
    """The engine raising is not the worker being down, so the reply does not say to log in."""
    thread_id = local.store.open_thread("atlas", "boom")
    reply = local.loop.run(TurnRequest(thread_id, "boom"))
    assert "ran into an error" in reply.text and "There is no Stream" in reply.text
    assert "logged in there" not in reply.text and reply.state == "done"


# --- the first models.lock ------------------------------------------------------------------------


def fake_cache(home: Path, repo: str) -> None:
    """A downloaded model in the Hugging Face cache layout, its weights a SHA-256-named blob."""
    folder = home / "hub" / ("models--" + repo.replace("/", "--"))
    snap = folder / "snapshots" / ("a" * 40)
    snap.mkdir(parents=True)
    (folder / "refs").mkdir()
    (folder / "refs" / "main").write_text("a" * 40)
    blobs = folder / "blobs"
    blobs.mkdir()
    blob = blobs / ("b" * 64)
    blob.write_text("weights")
    (snap / "model.safetensors").symlink_to(blob)
    (snap / "config.json").write_text("{}")


def test_seed_writes_a_checked_lock_from_the_plan(tmp_path: Path) -> None:
    """Every plan model is pinned to its downloaded revision; the lock passes 8.2 and 8.3."""
    plan = json.loads((ROOT / "config" / "models.plan.json").read_text())
    for entry in plan["catalog"].values():
        fake_cache(tmp_path, entry["repo"])
    result = seed(plan, [tmp_path / "missing", tmp_path])
    assert result.model_for(Family.CONVERSE) == "qwen3.6-35b-a3b"
    assert result.model_for(Family.CODE) == result.model_for(Family.CONVERSE)  # CDR-0002 (a)
    assert result.assignments[Family.REVIEW].strong_model == "qwen3.6-27b"  # CDR-0002 (c)
    assert all(a.kv_bits == 0 for a in result.assignments.values())  # CDR-0002 (d)
    entry = result.catalog["qwen3.6-35b-a3b"]
    assert entry.revision == "a" * 40 and len(entry.sha256) == 64 and entry.path.endswith("a" * 40)
    out = tmp_path / "models.lock"
    lockfile.dump(result, out)
    assert lockfile.load(out).plan.cdr_id == "CDR-0002"


def test_seed_refuses_a_missing_model(tmp_path: Path) -> None:
    """Nothing is written when a model is not downloaded."""
    plan = json.loads((ROOT / "config" / "models.plan.json").read_text())
    with pytest.raises(MissingModel):
        seed(plan, [tmp_path])


def test_router_payload_reaches_the_engine_but_not_the_ledger() -> None:
    """The words go to on_token; the ledger row holds counts only."""
    worker = script_worker()
    ledger = Ledger(":memory:")
    router = Router(worker, ledger, LEAD_ROLES)
    seen: list[str] = []
    payload = Payload(messages=({"role": "user", "content": "hi"},),
                      on_token=lambda t, a: seen.append(t.text))  # fmt: skip
    router.route(Request(role="Atlas", prompt_tokens=5), payload)
    assert "".join(seen).startswith("Hello from the local model")
    row = ledger.calls()[0]
    assert "Hello" not in json.dumps(row)
