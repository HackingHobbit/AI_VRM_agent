"""Conversation pipeline — orchestrator FSM + LLM + STT + tool use.

The renderer drives the FSM through wire events:
    chat.input → idle → thinking → speaking → idle
    voice.start / voice.audio / voice.stop → idle → listening → thinking → speaking → idle

Tool use (Phase 6): when MCP tools are available, the system prompt always
gets a tool listing injected (so the model is aware even on endpoints that
ignore the native `tools` parameter), and `_run_with_tools` runs an agentic
loop. Each round we accept EITHER native `tool_calls` OR a text sentinel
(`@@TOOL@@ {json}`) — the sentinel is filtered out of spoken text. Tools
auto-run unless blocked in settings.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

import base64

from aligner import visemes_for_text
from client import (
    LlmClient,
    Message,
    TextChunk,
    ToolCall,
    ToolCallsChunk,
    ToolsUnsupported,
)
from kokoro import KokoroTTS
from sentences import SentenceSplitter
from state import Fsm
from strip_tokens import TagStripper
from whisper import WhisperSTT

log = logging.getLogger(__name__)

# Safety cap on tool-call rounds per turn.
MAX_TOOL_ROUNDS = 6

# Prompt-fallback sentinel the model emits to request a tool.
_SENTINEL = "@@TOOL@@"


@dataclass
class TurnHandle:
    turn_id: str
    task: asyncio.Task[None]
    cancelled: asyncio.Event = field(default_factory=asyncio.Event)


EventSink = Callable[[dict[str, Any]], Awaitable[None]]


class Pipeline:
    """Per-connection orchestrator. `emit` is an awaitable that sends a wire
    event (matching sidecar/schema.py) back to the renderer."""

    def __init__(
        self,
        fsm: Fsm,
        llm: LlmClient,
        stt: WhisperSTT,
        tts: KokoroTTS,
        emit: EventSink,
        system_prompt: str,
        mcp: Any = None,
        blocked_tools: list[str] | None = None,
    ) -> None:
        self.fsm = fsm
        self.llm = llm
        self.stt = stt
        self.tts = tts
        self.emit = emit
        self.system_prompt = system_prompt
        self.mcp = mcp
        self.blocked_tools = set(blocked_tools or [])
        # None = untried; "native" once an endpoint accepts the tools param;
        # "prompt" once it rejects it. Sticky for the connection's lifetime.
        self._tool_mode: str | None = None
        self.history: list[Message] = []
        self._current: TurnHandle | None = None
        self._audio_buf = bytearray()
        self._capture_sr: int = 16000

    # ─── Chat (typed input) ────────────────────────────────────────────────

    async def chat(self, user_text: str, *, _skip_cancel: bool = False) -> None:
        if not _skip_cancel:
            await self.cancel_current()
        turn_id = uuid.uuid4().hex
        task = asyncio.create_task(self._run_turn(turn_id, user_text))
        self._current = TurnHandle(turn_id=turn_id, task=task)

    async def cancel_current(self) -> None:
        h = self._current
        if h is None or h.task.done():
            return
        h.cancelled.set()
        h.task.cancel()
        try:
            await h.task
        except (asyncio.CancelledError, Exception):
            pass
        self._current = None
        await self.fsm.force_idle()

    # ─── Voice (PTT / streaming audio) ─────────────────────────────────────

    async def voice_start(self) -> None:
        await self.cancel_current()
        self._audio_buf.clear()
        self._capture_sr = 16000
        await self.fsm.transition("listening")

    async def voice_audio(self, pcm16: bytes, sample_rate: int) -> None:
        if self.fsm.state != "listening":
            return
        if not pcm16:
            return
        self._audio_buf.extend(pcm16)
        self._capture_sr = sample_rate

    async def voice_stop(self) -> None:
        if self.fsm.state != "listening":
            return
        audio = bytes(self._audio_buf)
        sr = self._capture_sr
        self._audio_buf.clear()
        if not audio:
            await self.fsm.transition("idle")
            return

        await self.fsm.transition("thinking")
        try:
            text = await self.stt.transcribe(audio, sample_rate=sr)
        except Exception as exc:  # noqa: BLE001
            log.exception("stt failed")
            await self.emit({
                "type": "error",
                "payload": {"code": "stt_failed", "message": str(exc)},
            })
            await self.fsm.transition("idle")
            return

        if not text.strip():
            await self.fsm.transition("idle")
            return

        await self.emit({"type": "stt.final", "payload": {"text": text}})
        await self.chat(text, _skip_cancel=True)

    # ─── Turn runner (shared by chat + voice) ──────────────────────────────

    async def _run_turn(self, turn_id: str, user_text: str) -> None:
        if self.fsm.state != "thinking":
            await self.fsm.transition("thinking")
        self.history.append(Message(role="user", content=user_text))

        splitter = SentenceSplitter()
        stripper = TagStripper()
        spoken: list[str] = []  # clean assistant text, for history + speaking
        first_sentence = True

        async def speak(sentences: Any) -> None:
            nonlocal first_sentence
            for sentence in sentences:
                if first_sentence:
                    await self.fsm.transition("speaking")
                    first_sentence = False
                await self._speak_sentence(sentence)

        async def emit_text(text: str) -> None:
            if not text:
                return
            spoken.append(text)
            await self.emit({
                "type": "llm.token",
                "payload": {"turn_id": turn_id, "token": text},
            })
            await speak(splitter.push(text))

        tools = self._available_tools()
        try:
            if tools:
                await self._run_with_tools(tools, stripper, emit_text, spoken)
            else:
                await self._run_plain(stripper, emit_text, spoken)

            await emit_text(stripper.flush())
            await speak(splitter.flush())
        except asyncio.CancelledError:
            log.info("turn %s cancelled", turn_id)
            return
        except Exception as exc:  # noqa: BLE001
            log.exception("turn %s failed", turn_id)
            await self.emit({
                "type": "error",
                "payload": {"code": "llm_failed", "message": str(exc)},
            })
        finally:
            await self.emit({"type": "llm.done", "payload": {"turn_id": turn_id}})
            await self.fsm.transition("idle")

    # ─── Turn modes ─────────────────────────────────────────────────────────

    async def _run_plain(
        self, stripper: TagStripper, emit_text: Callable, spoken: list[str]
    ) -> None:
        """No tools — straight streaming completion."""
        messages = [Message(role="system", content=self.system_prompt), *self.history]
        async for item in self.llm.stream_chat(messages):
            if isinstance(item, TextChunk):
                await emit_text(stripper.feed(item.text))
        self.history.append(Message(role="assistant", content="".join(spoken)))

    async def _run_with_tools(
        self,
        tools: list[Any],
        stripper: TagStripper,
        emit_text: Callable,
        spoken: list[str],
    ) -> None:
        """Agentic loop. Each round streams a completion, accepting either a
        native tool_calls response or a text sentinel; the sentinel is never
        spoken. Tools auto-run (unless blocked); their results feed the next
        round until the model gives a plain-text answer."""
        system = self.system_prompt + "\n\n" + _build_tool_prompt(tools)
        messages = [Message(role="system", content=system), *self.history]
        tool_payload = [t.to_openai() for t in tools]

        for _ in range(MAX_TOOL_ROUNDS):
            use_native = self._tool_mode != "prompt"
            sentinel = SentinelFilter()
            native_calls: list[ToolCall] | None = None

            try:
                async for item in self.llm.stream_chat(
                    messages, tools=tool_payload if use_native else None
                ):
                    if isinstance(item, TextChunk):
                        await emit_text(sentinel.feed(stripper.feed(item.text)))
                    elif isinstance(item, ToolCallsChunk):
                        native_calls = item.calls
            except ToolsUnsupported:
                log.info("endpoint lacks native tools — using prompt sentinel")
                self._tool_mode = "prompt"
                continue  # retry this round without the tools param

            if self._tool_mode is None:
                self._tool_mode = "native"

            # Flush any text the strippers were holding back.
            await emit_text(sentinel.feed(stripper.flush()))
            await emit_text(sentinel.flush())

            if native_calls:
                await self._handle_native_calls(native_calls, messages)
                continue

            sentinel_call = sentinel.tool_call()
            if sentinel_call is not None:
                await self._handle_sentinel_call(
                    sentinel_call, sentinel.raw_text(), messages
                )
                continue

            # No tool requested — this round is the final answer.
            final = "".join(spoken).strip()
            if final:
                self.history.append(Message(role="assistant", content=final))
            return

        await emit_text("I wasn't able to finish using the tools to answer that.")

    async def _handle_native_calls(
        self, calls: list[ToolCall], messages: list[Message]
    ) -> None:
        assistant_msg = Message(
            role="assistant",
            content="",
            tool_calls=[_tool_call_wire(c) for c in calls],
        )
        messages.append(assistant_msg)
        self.history.append(assistant_msg)
        for call in calls:
            result = await self._exec_tool(call.name, _parse_args(call.arguments))
            tool_msg = Message(
                role="tool", content=result, tool_call_id=call.id, name=call.name
            )
            messages.append(tool_msg)
            self.history.append(tool_msg)

    async def _handle_sentinel_call(
        self,
        call: tuple[str, dict[str, Any]],
        raw_text: str,
        messages: list[Message],
    ) -> None:
        name, args = call
        # Record the model's raw request, then feed the result back as a user
        # turn (prompt-mode endpoints don't support the `tool` role).
        req = Message(role="assistant", content=raw_text)
        messages.append(req)
        self.history.append(req)
        result = await self._exec_tool(name, args)
        feedback = Message(
            role="user",
            content=(
                f"Tool {name} returned:\n{result}\n\n"
                "Use this to answer the user, or call another tool."
            ),
        )
        messages.append(feedback)
        self.history.append(feedback)

    # ─── Tool execution ──────────────────────────────────────────────────────

    def _available_tools(self) -> list[Any]:
        if self.mcp is None:
            return []
        return [t for t in self.mcp.list_tools() if t.name not in self.blocked_tools]

    async def _exec_tool(self, name: str, args: dict[str, Any]) -> str:
        call_id = uuid.uuid4().hex
        await self.emit({
            "type": "mcp.tool.call",
            "payload": {"call_id": call_id, "name": name, "args": args},
        })

        ok = True
        error: str | None = None
        if name in self.blocked_tools:
            result = f"Tool {name} is blocked by user settings."
            ok, error = False, "blocked"
        elif self.mcp is None:
            result = "No MCP client available."
            ok, error = False, "no_mcp"
        else:
            try:
                result = await self.mcp.call_tool(name, args)
                if result.startswith("ERROR:"):
                    ok, error = False, result
            except Exception as exc:  # noqa: BLE001
                log.exception("tool %s failed", name)
                result = f"ERROR: {exc}"
                ok, error = False, str(exc)

        await self.emit({
            "type": "mcp.tool.result",
            "payload": {
                "call_id": call_id,
                "name": name,
                "ok": ok,
                "result": result,
                "error": error,
            },
        })
        return result

    # ─── TTS ──────────────────────────────────────────────────────────────────

    async def _speak_sentence(self, text: str) -> None:
        sentence_id = uuid.uuid4().hex
        try:
            pcm16 = await self.tts.synthesize(text)
        except Exception as exc:  # noqa: BLE001
            log.warning("tts failed for sentence %r: %s", text[:80], exc)
            return

        sample_rate = self.tts.sample_rate
        duration_ms = (len(pcm16) // 2) * 1000 // sample_rate if pcm16 else 0
        visemes = visemes_for_text(text, duration_ms)
        audio_b64 = base64.b64encode(pcm16).decode("ascii") if pcm16 else ""

        await self.emit({
            "type": "tts.sentence",
            "payload": {
                "sentence_id": sentence_id,
                "text": text,
                "audio_b64": audio_b64,
                "sample_rate": sample_rate,
                "visemes": visemes,
            },
        })
        await self.emit({"type": "tts.start", "payload": {"sentence_id": sentence_id}})
        if duration_ms > 0:
            await asyncio.sleep(duration_ms / 1000)
        await self.emit({"type": "tts.end", "payload": {"sentence_id": sentence_id}})


# ─── Sentinel filtering ──────────────────────────────────────────────────────


class SentinelFilter:
    """Incrementally filters streamed text so a ``@@TOOL@@ {json}`` tool request
    is captured and never spoken. `feed()` returns text safe to display/speak
    now, withholding only a tail that might be the start of the marker. Once the
    marker is seen, everything after it is captured as the tool-call JSON."""

    def __init__(self, marker: str = _SENTINEL) -> None:
        self.marker = marker
        self._pending = ""  # text not yet known to be safe
        self._raw = ""  # everything fed, for prompt-mode bookkeeping
        self.captured = False
        self._json_buf = ""

    def feed(self, text: str) -> str:
        if not text:
            return ""
        self._raw += text
        if self.captured:
            self._json_buf += text
            return ""
        self._pending += text
        idx = self._pending.find(self.marker)
        if idx != -1:
            safe = self._pending[:idx]
            self.captured = True
            self._json_buf = self._pending[idx + len(self.marker):]
            self._pending = ""
            return safe
        # Hold back the longest suffix that could be a partial marker prefix.
        hold = _suffix_prefix_overlap(self._pending, self.marker)
        cut = len(self._pending) - hold
        safe = self._pending[:cut]
        self._pending = self._pending[cut:]
        return safe

    def flush(self) -> str:
        if self.captured:
            return ""
        out = self._pending
        self._pending = ""
        return out

    def raw_text(self) -> str:
        return self._raw

    def tool_call(self) -> tuple[str, dict[str, Any]] | None:
        if not self.captured:
            return None
        m = re.search(r"\{.*\}", self._json_buf, re.S)
        if not m:
            return None
        try:
            obj = json.loads(m.group(0))
        except json.JSONDecodeError:
            return None
        name = obj.get("name")
        if not isinstance(name, str) or not name:
            return None
        args = obj.get("args")
        return name, args if isinstance(args, dict) else {}


def _suffix_prefix_overlap(s: str, marker: str) -> int:
    """Largest k (< len(marker)) such that s ends with marker[:k]."""
    maxk = min(len(s), len(marker) - 1)
    for k in range(maxk, 0, -1):
        if s.endswith(marker[:k]):
            return k
    return 0


# ─── Module helpers ──────────────────────────────────────────────────────────


def _tool_call_wire(call: ToolCall) -> dict[str, Any]:
    return {
        "id": call.id,
        "type": "function",
        "function": {"name": call.name, "arguments": call.arguments},
    }


def _parse_args(arguments: str) -> dict[str, Any]:
    if not arguments:
        return {}
    try:
        obj = json.loads(arguments)
        return obj if isinstance(obj, dict) else {}
    except json.JSONDecodeError:
        return {}


def _build_tool_prompt(tools: list[Any]) -> str:
    lines = ["You have access to the following tools:", ""]
    for t in tools:
        props = t.input_schema.get("properties", {}) if t.input_schema else {}
        schema = json.dumps(props, separators=(",", ":"))
        desc = (t.description or "").split("\n")[0]
        lines.append(f"- {t.name}: {desc} | args: {schema}")
    lines += [
        "",
        "To use a tool, call it directly (function calling). If function "
        "calling isn't available, instead reply with EXACTLY one line and "
        "nothing else:",
        f'{_SENTINEL} {{"name": "<tool>", "args": {{ ... }}}}',
        "After you receive the tool result, either call another tool the same "
        "way or give your final answer in plain text (no sentinel).",
    ]
    return "\n".join(lines)
