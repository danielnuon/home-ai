"""Adversarial tests for vault_tools: class_for and hostile arguments."""

import pytest

from aiplatform.tool_server.identity import DataClass, Identity
from aiplatform.tool_server.vault_tools import VaultToolError, VaultTools, class_for


def _identity(
    workspace_class: DataClass = DataClass.INTERNAL,
    clearance: DataClass = DataClass.INTERNAL,
    seen_restricted: bool = False,
) -> Identity:
    return Identity(
        agent="a",
        profile="P01",
        workspace="w",
        workspace_class=workspace_class,
        clearance=clearance,
        principals=frozenset(),
        seen_restricted=seen_restricted,
    )


# ---------------------------------------------------------------------------
# Test 1: every (workspace_class, clearance, cls, write, seen_restricted)
#         combination with workspace_class <= clearance
# ---------------------------------------------------------------------------

_WORKSPACE_CLASSES = [DataClass.PUBLIC, DataClass.INTERNAL, DataClass.RESTRICTED]
_CLEARANCES = [DataClass.PUBLIC, DataClass.INTERNAL, DataClass.RESTRICTED]
_CLS_NAMES = ["public", "internal", "restricted"]
_WRITE_VALUES = [False, True]
_SEEN_VALUES = [False, True]


def _expected_class(
    workspace_class: DataClass,
    clearance: DataClass,
    cls_name: str,
    write: bool,
    seen_restricted: bool,
) -> DataClass | None:
    """Return the expected DataClass or None if VaultToolError is expected."""
    if cls_name not in ("public", "internal", "restricted"):
        return None
    cls = DataClass[cls_name.upper()]
    if cls > clearance:
        return None
    if not write and cls > workspace_class:
        return None
    if write:
        if cls < workspace_class:
            return None
        if seen_restricted and cls != DataClass.RESTRICTED:
            return None
    return cls


@pytest.mark.parametrize(
    "workspace_class,clearance,cls_name,write,seen_restricted",
    [
        (wc, cl, cn, w, s)
        for wc in _WORKSPACE_CLASSES
        for cl in _CLEARANCES
        for cn in _CLS_NAMES
        for w in _WRITE_VALUES
        for s in _SEEN_VALUES
        if wc <= cl
    ],
)
def test_class_for_every_combination(
    workspace_class: DataClass,
    clearance: DataClass,
    cls_name: str,
    write: bool,
    seen_restricted: bool,
) -> None:
    """Parametrized test over every valid combination with workspace_class <= clearance."""
    who = _identity(
        workspace_class=workspace_class,
        clearance=clearance,
        seen_restricted=seen_restricted,
    )
    args = {"cls": cls_name}
    expected = _expected_class(workspace_class, clearance, cls_name, write, seen_restricted)
    if expected is None:
        with pytest.raises(VaultToolError):
            class_for(who, args, write=write)
    else:
        result = class_for(who, args, write=write)
        assert result == expected


# ---------------------------------------------------------------------------
# Test 2: refused cls values
# ---------------------------------------------------------------------------

_REFUSED_CLS = ["Internal", " internal", "internal\n", None, 1, True]


@pytest.mark.parametrize("bad_cls", _REFUSED_CLS)
def test_refused_cls_values(bad_cls) -> None:
    r"""Refused cls values like Internal, internal, internal newline, None, 1, True are rejected."""
    who = _identity()
    args = {"cls": bad_cls}
    with pytest.raises(VaultToolError, match="cls must be public, internal or restricted"):
        class_for(who, args, write=False)


# ---------------------------------------------------------------------------
# Test 3: a refused call never calls the fake client
# ---------------------------------------------------------------------------


class _FakeClient:
    """A fake AivaultClient that records calls and returns a simple dict."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple]] = []

    def read(self, cls: DataClass, rel: str) -> dict:
        self.calls.append(("read", (cls, rel)))
        return {"ok_from": "read"}

    def list(self, cls: DataClass, folder: str) -> dict:
        self.calls.append(("list", (cls, folder)))
        return {"ok_from": "list"}

    def search(self, cls: DataClass, query: str, limit: int) -> dict:
        self.calls.append(("search", (cls, query, limit)))
        return {"ok_from": "search"}

    def draft(self, cls: DataClass, name: str, text: str) -> dict:
        self.calls.append(("draft", (cls, name, text)))
        return {"ok_from": "draft"}


def test_refused_call_never_calls_client() -> None:
    """A refused call never calls the fake client (it records nothing)."""
    fake = _FakeClient()
    who = _identity()
    # cls=restricted is above clearance=INTERNAL, so refused
    with pytest.raises(VaultToolError):
        class_for(who, {"cls": "restricted"}, write=False)
    assert fake.calls == []


# ---------------------------------------------------------------------------
# Test 4: rel, folder, query, name, text that are missing, "", None or a list
#         are refused before the client is called
# ---------------------------------------------------------------------------

_BAD_STR_VALUES = ["", None, []]


@pytest.mark.parametrize("bad_val", _BAD_STR_VALUES)
def test_missing_or_bad_rel(bad_val) -> None:
    """Missing, empty, None or list rel is refused before the client is called."""
    fake = _FakeClient()
    tools = VaultTools(fake)  # type: ignore[arg-type]
    who = _identity()
    args: dict = {"cls": "public"}
    if bad_val is not None:
        args["rel"] = bad_val
    with pytest.raises(VaultToolError, match="rel must be a non-empty string"):
        tools.read(who, args)
    assert fake.calls == []


@pytest.mark.parametrize("bad_val", _BAD_STR_VALUES)
def test_missing_or_bad_folder(bad_val) -> None:
    """Missing, empty, None or list folder is refused before the client is called."""
    fake = _FakeClient()
    tools = VaultTools(fake)  # type: ignore[arg-type]
    who = _identity()
    args: dict = {"cls": "public"}
    if bad_val is not None:
        args["folder"] = bad_val
    with pytest.raises(VaultToolError, match="folder must be a non-empty string"):
        tools.list(who, args)
    assert fake.calls == []


@pytest.mark.parametrize("bad_val", _BAD_STR_VALUES)
def test_missing_or_bad_query(bad_val) -> None:
    """Missing, empty, None or list query is refused before the client is called."""
    fake = _FakeClient()
    tools = VaultTools(fake)  # type: ignore[arg-type]
    who = _identity()
    args: dict = {"cls": "public"}
    if bad_val is not None:
        args["query"] = bad_val
    with pytest.raises(VaultToolError, match="query must be a non-empty string"):
        tools.search(who, args)
    assert fake.calls == []


@pytest.mark.parametrize("bad_val", _BAD_STR_VALUES)
def test_missing_or_bad_name(bad_val) -> None:
    """Missing, empty, None or list name is refused before the client is called."""
    fake = _FakeClient()
    tools = VaultTools(fake)  # type: ignore[arg-type]
    who = _identity(workspace_class=DataClass.PUBLIC)
    args: dict = {"cls": "public", "text": "hello"}
    if bad_val is not None:
        args["name"] = bad_val
    with pytest.raises(VaultToolError, match="name must be a non-empty string"):
        tools.draft(who, args)
    assert fake.calls == []


@pytest.mark.parametrize("bad_val", _BAD_STR_VALUES)
def test_missing_or_bad_text(bad_val) -> None:
    """Missing, empty, None or list text is refused before the client is called."""
    fake = _FakeClient()
    tools = VaultTools(fake)  # type: ignore[arg-type]
    who = _identity(workspace_class=DataClass.PUBLIC)
    args: dict = {"cls": "public", "name": "foo.md"}
    if bad_val is not None:
        args["text"] = bad_val
    with pytest.raises(VaultToolError, match="text must be a non-empty string"):
        tools.draft(who, args)
    assert fake.calls == []


# ---------------------------------------------------------------------------
# Test 5: extra keys in args are not passed to the client
# ---------------------------------------------------------------------------


def test_extra_keys_not_passed_to_client() -> None:
    """Extra keys in args (e.g. 'op': 'job.draft') are not passed to the client."""
    fake = _FakeClient()
    tools = VaultTools(fake)  # type: ignore[arg-type]
    who = _identity()
    args = {"cls": "public", "rel": "foo.md", "op": "job.draft"}
    result = tools.read(who, args)
    assert result == {"ok_from": "read"}
    assert fake.calls == [("read", (DataClass.PUBLIC, "foo.md"))]


def test_extra_keys_not_passed_to_client_draft() -> None:
    """Extra keys in args (e.g. 'op': 'job.draft') are not passed to the client for draft."""
    fake = _FakeClient()
    tools = VaultTools(fake)  # type: ignore[arg-type]
    who = _identity(workspace_class=DataClass.PUBLIC)
    args = {"cls": "public", "name": "foo.md", "text": "hello", "op": "job.draft"}
    result = tools.draft(who, args)
    assert result == {"ok_from": "draft"}
    assert fake.calls == [("draft", (DataClass.PUBLIC, "foo.md", "hello"))]
