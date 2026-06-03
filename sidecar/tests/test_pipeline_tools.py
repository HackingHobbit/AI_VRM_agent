"""End-to-end test of the agentic tool loop.

Uses a fake LLM (no network) that requests a tool on the first round and gives
a final answer on the second, driving the *real* bundled demo MCP server. This
exercises the native tool path, the MCP round-trip, and the wire events without
needing a tool-capable LLM endpoint.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from client import TextChunk, ToolCall, ToolCallsChunk, ToolsUnsupported  # noqa: E402
from mcp_client import McpClient  # noqa: E402
from pipeline import Pipeline, SentinelFilter  # noqa: E402
from state import Fsm  # noqa: E402


def test_sentinel_filter_passes_plain_text():
    f = SentinelFilter()
    out = f.feed("Hello there, the answer is 42.")
    out += f.flush()
    assert out == "Hello there, the answer is 42."
    assert f.tool_call() is None


def test_sentinel_filter_suppresses_and_parses_split_marker():
    f = SentinelFilter()
    spoken = ""
    # Marker split across chunks; preamble text should still be spoken.
    for chunk in ["Sure! ", "@@TO", "OL@@ ", '{"name": "demo__echo", ', '"args": {"text": "hi"}}']:
        spoken += f.feed(chunk)
    spoken += f.flush()
    assert spoken == "Sure! "  # nothing of the sentinel leaked into spoken text
    assert "@@TOOL@@" not in spoken
    assert f.tool_call() == ("demo__echo", {"text": "hi"})

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class FakeLlm:
    """Round 1: ask for demo__add(2, 40). Round 2: final answer."""

    def __init__(self) -> None:
        self.rounds = 0

    async def stream_chat(self, messages, *, tools=None, **kw):  # noqa: ANN001
        self.rounds += 1
        if self.rounds == 1:
            yield ToolCallsChunk(
                calls=[
                    ToolCall(id="c1", name="demo__add", arguments='{"a": 2, "b": 40}')
                ]
            )
        else:
            yield TextChunk(text="The answer is 42.")

    async def complete(self, messages, **kw):  # noqa: ANN001
        return ""


class FakeLlmNoNative:
    """Rejects the native tools param (forcing the prompt-sentinel path), then
    streams a sentinel on the first text round and a final answer on the next."""

    def __init__(self) -> None:
        self.text_rounds = 0

    async def stream_chat(self, messages, *, tools=None, **kw):  # noqa: ANN001
        if tools:
            raise ToolsUnsupported("this endpoint has no native tools")
            yield  # pragma: no cover — makes this an async generator
        self.text_rounds += 1
        if self.text_rounds == 1:
            yield TextChunk(text='@@TOOL@@ {"name": "demo__add", "args": {"a": 1, "b": 2}}')
        else:
            yield TextChunk(text="The total is 3.")


class FakeTts:
    sample_rate = 24000

    async def synthesize(self, text: str) -> bytes:
        return b""


def _types(events: list[dict]) -> list[str]:
    return [e["type"] for e in events]


def test_native_tool_loop_runs_demo_tool():
    async def inner():
        events: list[dict] = []

        async def emit(e: dict) -> None:
            events.append(e)

        mcp = McpClient(
            servers=[
                {
                    "name": "demo",
                    "command": "${PYTHON}",
                    "args": ["sidecar/mcp_servers/demo.py"],
                    "env": {},
                    "enabled": True,
                }
            ],
            project_root=PROJECT_ROOT,
        )
        await mcp.start()
        try:
            llm = FakeLlm()
            pipe = Pipeline(
                fsm=Fsm(),
                llm=llm,
                stt=None,
                tts=FakeTts(),
                emit=emit,
                system_prompt="you are a test",
                mcp=mcp,
                blocked_tools=[],
            )
            await pipe._run_turn("t1", "what is 2 plus 40?")
            return events, llm, pipe
        finally:
            await mcp.aclose()

    events, llm, pipe = asyncio.run(inner())

    # The model went two rounds: tool call, then answer.
    assert llm.rounds == 2

    calls = [e for e in events if e["type"] == "mcp.tool.call"]
    results = [e for e in events if e["type"] == "mcp.tool.result"]
    assert len(calls) == 1
    assert calls[0]["payload"]["name"] == "demo__add"
    assert calls[0]["payload"]["args"] == {"a": 2, "b": 40}

    assert len(results) == 1
    assert results[0]["payload"]["ok"] is True
    assert "42" in results[0]["payload"]["result"]

    # The final answer was streamed to the chat panel.
    tokens = "".join(
        e["payload"]["token"] for e in events if e["type"] == "llm.token"
    )
    assert "42" in tokens

    # History ends with the assistant's final answer.
    assert pipe.history[-1].role == "assistant"
    assert "42" in pipe.history[-1].content


def test_prompt_fallback_tool_loop():
    async def inner():
        events: list[dict] = []

        async def emit(e: dict) -> None:
            events.append(e)

        mcp = McpClient(
            servers=[
                {
                    "name": "demo",
                    "command": "${PYTHON}",
                    "args": ["sidecar/mcp_servers/demo.py"],
                    "env": {},
                    "enabled": True,
                }
            ],
            project_root=PROJECT_ROOT,
        )
        await mcp.start()
        try:
            llm = FakeLlmNoNative()
            pipe = Pipeline(
                fsm=Fsm(),
                llm=llm,
                stt=None,
                tts=FakeTts(),
                emit=emit,
                system_prompt="test",
                mcp=mcp,
                blocked_tools=[],
            )
            await pipe._run_turn("t1", "add 1 and 2")
            return events, pipe
        finally:
            await mcp.aclose()

    events, pipe = asyncio.run(inner())

    # We fell back to prompt mode and it stuck.
    assert pipe._tool_mode == "prompt"

    results = [e for e in events if e["type"] == "mcp.tool.result"]
    assert len(results) == 1
    assert results[0]["payload"]["ok"] is True
    assert "3" in results[0]["payload"]["result"]

    tokens = "".join(
        e["payload"]["token"] for e in events if e["type"] == "llm.token"
    )
    assert "total is 3" in tokens.lower()
    # The tool sentinel must never reach the chat panel as spoken text.
    assert "@@TOOL@@" not in tokens


def test_blocked_tool_is_not_executed():
    async def inner():
        events: list[dict] = []

        async def emit(e: dict) -> None:
            events.append(e)

        mcp = McpClient(
            servers=[
                {
                    "name": "demo",
                    "command": "${PYTHON}",
                    "args": ["sidecar/mcp_servers/demo.py"],
                    "env": {},
                    "enabled": True,
                }
            ],
            project_root=PROJECT_ROOT,
        )
        await mcp.start()
        try:
            pipe = Pipeline(
                fsm=Fsm(),
                llm=FakeLlm(),
                stt=None,
                tts=FakeTts(),
                emit=emit,
                system_prompt="test",
                mcp=mcp,
                blocked_tools=["demo__add"],
            )
            # demo__add is blocked, so it shouldn't even be offered to the model.
            tools = pipe._available_tools()
            return [t.name for t in tools]
        finally:
            await mcp.aclose()

    names = asyncio.run(inner())
    assert "demo__add" not in names
    assert "demo__echo" in names
