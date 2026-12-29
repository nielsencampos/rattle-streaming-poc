"""
Test Capture Answers

What the library in Rattle has to answer, beside what our servers in Python and Go answered, and
beside the official models of the protocol. The tests of `rattle/tremor_mcp` compare its bytes with
the same lines.
"""

import copy
import json
import re
import sys
from pathlib import Path
from typing import Any

import pytest
from mcp_types import UNSUPPORTED_PROTOCOL_VERSION, _v2025_11_25, _v2026_07_28
from mcp_types.jsonrpc import JSONRPCError
from pydantic import ValidationError

from capture_answers import NAME, capture, main
from capture_mcp import OUT
from compare_mcp import NEW, OLD
from rattle_testdata import McpExchange, mcp_answer, mcp_by_hand, mcp_captured

KEPT: list[dict[str, Any]] = json.loads((OUT / NAME).read_text(encoding="utf-8"))["conversations"]
PYTHON = f"{sys.executable} -m tremor_mcp.main"
SERVER, EXCHANGES = mcp_captured()
PREFIX = "io.modelcontextprotocol/"
MODELS = {NEW: _v2026_07_28, OLD: _v2025_11_25}
# The model of each result. The library also has a table of them, but there a call may have another
# kind of result, and then an answer with no content is good.
RESULTS = {
    "server/discover": "DiscoverResult",
    "initialize": "InitializeResult",
    "ping": "EmptyResult",
    "tools/list": "ListToolsResult",
    "tools/call": "CallToolResult",
}


def same_but_for_now(one: object, other: object) -> bool:
    """
    Compare two answers, or two captures, with no regard to the time when each one was asked.

    Args:
        one (object): The first.
        other (object): The second.

    Returns:
        bool: True if they are the same.
    """
    first, second = (
        json.loads(re.sub(r'now\\":\\"[0-9T:.-]{23}Z', "", json.dumps(value)))
        for value in (one, other)
    )
    return bool(first == second)


def without_what_is_free(answer: dict[str, Any]) -> dict[str, Any]:
    """
    Leave out of an answer what each server may have in its own way, by `docs/mcp.md`, and nothing
    else.

    Args:
        answer (dict[str, Any]): The answer.

    Returns:
        dict[str, Any]: The rest of it.
    """
    answer = copy.deepcopy(answer)
    result, error = answer.get("result", {}), answer.get("error", {})
    # The name of the server and its version.
    result.pop("serverInfo", None)
    result.get("_meta", {}).pop(f"{PREFIX}serverInfo", None)
    # The fields about cache. The library of Go writes them in the old version too.
    result.pop("ttlMs", None)
    result.pop("cacheScope", None)
    # What the server announces beyond the tools: the versions, which come from each library, and
    # whether the list of tools may change. Python says that it does not, and the others nothing.
    result.pop("supportedVersions", None)
    result.get("capabilities", {}).get("tools", {}).pop("listChanged", None)
    # That a good answer is no error: Python says it, and the others leave it out.
    if result.get("isError") is False:
        del result["isError"]
    # The words of an error of the protocol, and the versions of it. The one asked for stays.
    error.pop("message", None)
    if error.get("code") == UNSUPPORTED_PROTOCOL_VERSION:
        del error["data"]["supported"]
    else:
        error.pop("data", None)
    return answer


def ours(one: McpExchange) -> Any:
    """
    Give the answer of the library in Rattle, whose bytes its own tests compare.

    Args:
        one (McpExchange): The exchange.

    Returns:
        Any: The answer, or None if there is none.
    """
    return json.loads(mcp_answer(SERVER, one) or "null")


@pytest.mark.parametrize("name", ["python", "go"])
def test_the_answers_are_the_same_but_for_what_is_free(name: str) -> None:
    """
    Each captured request gets the same from the library in Rattle.

    Args:
        name (str): The server.
    """
    kept = [one for talk in KEPT for one in talk["exchanges"]]
    assert [one["request"] for one in kept] == [one.line for one in EXCHANGES]

    for one, exchange in zip(kept, EXCHANGES, strict=True):
        if one[name] is None:
            assert ours(exchange) is None
        else:
            came, wanted = (without_what_is_free(it) for it in (one[name], ours(exchange)))
            assert same_but_for_now(came, wanted)


def valid(line: str, version: str, answer: str) -> None:
    """
    Check an answer with the official models of Python for its version.

    Args:
        line (str): The request.
        version (str): The version of the answer.
        answer (str): The answer.
    """
    message, came = json.loads(line), json.loads(answer)
    models = MODELS[version]
    if "error" in came:
        JSONRPCError.model_validate_json(answer)
        models.JSONRPCErrorResponse.model_validate_json(answer)
        if came["error"]["code"] == UNSUPPORTED_PROTOCOL_VERSION:
            _v2026_07_28.UnsupportedProtocolVersionError.model_validate_json(answer)
        return
    models.JSONRPCResultResponse.model_validate_json(answer)
    model = getattr(models, RESULTS[message["method"]])
    model.model_validate(came["result"])
    # The models let a name pass that they do not know. These are the ones that they do.
    known = {field.alias or name for name, field in model.model_fields.items()}
    assert came["result"].keys() <= known


def test_the_answers_are_good_for_the_official_models() -> None:
    """
    So are the ones to what was captured and to the lines by hand, of every kind and in both
    versions.
    """
    seen = set()
    for server, exchanges in (mcp_captured(), mcp_by_hand()):
        for one in exchanges:
            if answer := mcp_answer(server, one):
                kind = one.decision.partition(" ")[0]
                version = NEW if f'"{NEW}"' in one.line else OLD
                valid(one.line, version, answer)
                seen.add((kind, version, one.is_error, one.exists))
    kinds = {(kind, version) for kind, version, *_ in seen}
    both = {(kind, version) for kind in ("list", "call", "refuse") for version in (NEW, OLD)}
    assert kinds == both | {("discover", NEW), ("initialize", OLD), ("ping", OLD)}
    assert {(NEW, False), (NEW, True), (OLD, True), (OLD, False)} == {
        (version, is_error) for kind, version, is_error, exists in seen if kind == "call" and exists
    }


@pytest.mark.parametrize(
    ("method", "lost"),
    [
        ("server/discover", ["resultType", "ttlMs", "cacheScope", "supportedVersions"]),
        ("tools/list", ["resultType", "ttlMs", "cacheScope", "tools"]),
        ("tools/call", ["resultType", "content"]),
    ],
)
def test_the_models_ask_for_these_names(method: str, lost: list[str]) -> None:
    """
    So the test above would see an answer that has not one of them.

    Args:
        method (str): The method, in the new version.
        lost (list[str]): The names that it needs.
    """
    good = next(
        ours(one)["result"]
        for one in EXCHANGES
        if f'"{method}"' in one.line and NEW in one.line and "result" in ours(one)
    )
    model = getattr(_v2026_07_28, RESULTS[method])
    for name in lost:
        with pytest.raises(ValidationError, match=name):
            model.model_validate({k: v for k, v in good.items() if k != name})


def test_nothing_is_of_who_captured_them() -> None:
    """
    The names of the servers are the only thing in the answers that is not in the contract or in
    the rows of the test. No folder is there.
    """
    text = json.dumps(KEPT)
    assert set(re.findall(r'"name": "(tremor-[a-z]+)"', text)) == {"tremor-python", "tremor-go"}
    assert not re.search(r"/home/|/tmp/|/Users/|@[a-z]+\.", text)


def test_the_server_in_python_answers_what_is_kept() -> None:
    """
    A new capture of it is the one of `testdata/`, but for the time.
    """
    kept = copy.deepcopy(KEPT)
    for talk in kept:
        for one in talk["exchanges"]:
            del one["go"]
    assert same_but_for_now(capture({"python": PYTHON}), kept)


def test_both_servers_answer_what_is_kept(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    The whole capture is the one of `testdata/`, but for the time. The CI runs this one in the job
    of Go.

    Args:
        tmp_path (Path): Where the capture goes.
        capsys (pytest.CaptureFixture[str]): What it prints.
    """
    assert main(["--out", str(tmp_path / "new")]) == 0
    assert capsys.readouterr().out == f"{tmp_path / 'new' / NAME}\n"
    found = json.loads((tmp_path / "new" / NAME).read_text(encoding="utf-8"))
    assert same_but_for_now(found["conversations"], KEPT)
