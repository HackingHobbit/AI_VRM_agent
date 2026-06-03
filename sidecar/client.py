"""OpenAI-compatible chat-completions client with tool-calling support.

Talks to any server that speaks the OpenAI `/v1/chat/completions` SSE protocol —
mlx_lm.server, llama.cpp, vLLM, Ollama (via `/v1`), or the OpenAI API itself.

Tool use has two paths, chosen by the pipeline:
  • Native — pass `tools=` to `stream_chat`; the server returns `tool_calls`
    deltas which we accumulate and surface as a `ToolCallsChunk`.
  • Prompt fallback — for endpoints without native function-calling, the
    pipeline injects tool docs into the prompt and uses `complete()` (a plain
    non-streaming completion) to read back the model's tool request.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

import httpx


@dataclass
class Message:
    role: str  # system | user | assistant | tool
    content: str
    # For assistant messages that request tools (OpenAI `tool_calls` shape).
    tool_calls: list[dict[str, Any]] | None = None
    # For tool-result messages.
    tool_call_id: str | None = None
    name: str | None = None


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str  # raw JSON string as emitted by the model


@dataclass
class TextChunk:
    text: str


@dataclass
class ToolCallsChunk:
    calls: list[ToolCall]


StreamItem = TextChunk | ToolCallsChunk


class ToolsUnsupported(Exception):
    """Raised when an endpoint rejects a tools-bearing request, so the pipeline
    can retry in prompt-fallback mode."""


def _message_to_wire(m: Message) -> dict[str, Any]:
    if m.role == "tool":
        return {
            "role": "tool",
            "content": m.content,
            "tool_call_id": m.tool_call_id or "",
            "name": m.name or "",
        }
    out: dict[str, Any] = {"role": m.role, "content": m.content}
    if m.tool_calls:
        out["tool_calls"] = m.tool_calls
    return out


class LlmClient:
    def __init__(
        self,
        endpoint: str,
        model: str,
        api_key: str = "",
        timeout: float = 120.0,
    ) -> None:
        self.endpoint = endpoint.rstrip("/")
        self.model = model
        self.api_key = api_key
        self._client = httpx.AsyncClient(timeout=timeout)

    def update(self, endpoint: str, model: str, api_key: str = "") -> None:
        """Re-target this client at a new endpoint without disposing the
        underlying httpx pool."""
        self.endpoint = endpoint.rstrip("/")
        self.model = model
        self.api_key = api_key

    async def close(self) -> None:
        await self._client.aclose()

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    async def list_models(self) -> list[str]:
        url = f"{self.endpoint}/models"
        resp = await self._client.get(url, headers=self._headers(), timeout=5.0)
        resp.raise_for_status()
        body = resp.json()
        data = body.get("data") or []
        out: list[str] = []
        for entry in data:
            mid = entry.get("id") if isinstance(entry, dict) else None
            if isinstance(mid, str):
                out.append(mid)
        return sorted(out)

    async def stream_chat(
        self,
        messages: list[Message],
        *,
        tools: list[dict[str, Any]] | None = None,
        max_tokens: int = 1024,
        temperature: float = 0.7,
        stop: list[str] | None = None,
    ) -> AsyncIterator[StreamItem]:
        """Stream a turn. Yields `TextChunk` for content deltas; if the model
        requests tools, yields a single `ToolCallsChunk` once the calls are
        fully assembled. Raises `ToolsUnsupported` if `tools` were sent and the
        endpoint rejects them."""
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [_message_to_wire(m) for m in messages],
            "stream": True,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if stop:
            payload["stop"] = stop
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        url = f"{self.endpoint}/chat/completions"
        # index -> {id, name, args}
        acc: dict[int, dict[str, str]] = {}

        try:
            async with self._client.stream(
                "POST", url, json=payload, headers=self._headers()
            ) as resp:
                if tools and resp.status_code in (400, 404, 422, 501):
                    raise ToolsUnsupported(
                        f"endpoint returned {resp.status_code} for a tools request"
                    )
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line or not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        obj = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    choices = obj.get("choices") or []
                    if not choices:
                        continue
                    delta = choices[0].get("delta") or {}
                    token = delta.get("content")
                    if token:
                        yield TextChunk(text=token)
                    for tc in delta.get("tool_calls") or []:
                        _accumulate_tool_call(acc, tc)
        except httpx.HTTPStatusError as exc:
            if tools and exc.response.status_code in (400, 404, 422, 501):
                raise ToolsUnsupported(str(exc)) from exc
            raise

        if acc:
            calls = [
                ToolCall(
                    id=acc[i].get("id") or f"call_{i}",
                    name=acc[i].get("name", ""),
                    arguments=acc[i].get("args", "") or "{}",
                )
                for i in sorted(acc)
                if acc[i].get("name")
            ]
            if calls:
                yield ToolCallsChunk(calls=calls)

    async def complete(
        self,
        messages: list[Message],
        *,
        max_tokens: int = 1024,
        temperature: float = 0.7,
    ) -> str:
        """Non-streaming completion — returns the full assistant content. Used
        by the prompt-fallback tool path."""
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [_message_to_wire(m) for m in messages],
            "stream": False,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        url = f"{self.endpoint}/chat/completions"
        resp = await self._client.post(url, json=payload, headers=self._headers())
        resp.raise_for_status()
        obj = resp.json()
        choices = obj.get("choices") or []
        if not choices:
            return ""
        return choices[0].get("message", {}).get("content") or ""


def _accumulate_tool_call(acc: dict[int, dict[str, str]], tc: dict[str, Any]) -> None:
    """Fold one streamed tool_call delta into the accumulator. `id` and
    `function.name` typically arrive whole on the first delta for an index;
    `function.arguments` streams as concatenated string fragments."""
    idx = tc.get("index", 0)
    entry = acc.setdefault(idx, {"id": "", "name": "", "args": ""})
    if tc.get("id"):
        entry["id"] = tc["id"]
    fn = tc.get("function") or {}
    if fn.get("name"):
        entry["name"] = fn["name"]
    if fn.get("arguments"):
        entry["args"] += fn["arguments"]
