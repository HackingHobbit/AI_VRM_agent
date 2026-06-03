"""MCP client for tool use.

Connects to MCP servers configured under `config.mcp.servers` (stdio
transport), lists their tools, and invokes them on demand. Tool names are
namespaced as ``<server>__<tool>`` so multiple servers can't collide and the
exposed name is a valid OpenAI function name (``^[A-Za-z0-9_-]+$``).

Lifecycle note: `start()` and `aclose()` MUST run in the same asyncio task
(we drive both from the FastAPI lifespan task). The stdio transport opens an
anyio task group / cancel scope on enter; tearing it down from a different
task than it was created in raises "cancel scope in a different task". Calling
`call_tool()` from another task (the WS handler) is fine — that only sends and
receives over the session's streams.
"""

from __future__ import annotations

import logging
import sys
from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

log = logging.getLogger("sidecar.mcp")


@dataclass
class ToolSpec:
    name: str  # exposed, namespaced name: "<server>__<tool>"
    tool_name: str  # raw tool name on the server
    server: str
    description: str
    input_schema: dict[str, Any] = field(default_factory=dict)

    def to_wire(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "server": self.server,
            "description": self.description,
            "input_schema": self.input_schema,
        }

    def to_openai(self) -> dict[str, Any]:
        """OpenAI-style function/tool schema for the chat-completions API."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.input_schema or {"type": "object", "properties": {}},
            },
        }


class McpClient:
    def __init__(self, servers: list[dict[str, Any]], project_root: Path) -> None:
        self._server_cfgs = servers
        self._root = project_root
        self._stack = AsyncExitStack()
        self._sessions: dict[str, ClientSession] = {}
        self._tools: list[ToolSpec] = []
        self._tool_map: dict[str, tuple[str, str]] = {}  # exposed -> (server, raw)
        self._started = False

    # ─── Lifecycle ──────────────────────────────────────────────────────────

    async def start(self) -> None:
        """Connect to every enabled server. Individual server failures are
        logged and skipped so one bad config can't take the whole app down."""
        if self._started:
            return
        for cfg in self._server_cfgs:
            if not cfg.get("enabled", True):
                continue
            name = cfg.get("name", "?")
            try:
                await self._connect(cfg)
                log.info("MCP server %r connected", name)
            except Exception as exc:  # noqa: BLE001
                log.warning("MCP server %r failed to start: %s", name, exc)
        self._started = True

    async def _connect(self, cfg: dict[str, Any]) -> None:
        name = cfg["name"]
        command = self._resolve_command(str(cfg["command"]))
        args = [self._resolve_arg(str(a)) for a in cfg.get("args", [])]
        env = cfg.get("env") or None
        params = StdioServerParameters(command=command, args=args, env=env)

        read, write = await self._stack.enter_async_context(stdio_client(params))
        session = await self._stack.enter_async_context(ClientSession(read, write))
        await session.initialize()
        self._sessions[name] = session

        resp = await session.list_tools()
        for t in resp.tools:
            exposed = f"{name}__{t.name}"
            spec = ToolSpec(
                name=exposed,
                tool_name=t.name,
                server=name,
                description=t.description or "",
                input_schema=dict(t.inputSchema or {}),
            )
            self._tools.append(spec)
            self._tool_map[exposed] = (name, t.name)

    async def aclose(self) -> None:
        await self._stack.aclose()
        self._sessions.clear()
        self._tools.clear()
        self._tool_map.clear()
        self._started = False

    # ─── Queries / calls ────────────────────────────────────────────────────

    def list_tools(self) -> list[ToolSpec]:
        return list(self._tools)

    def has_tools(self) -> bool:
        return bool(self._tools)

    async def call_tool(self, exposed_name: str, args: dict[str, Any]) -> str:
        """Invoke a tool by its exposed name and return a text rendering of the
        result. Raises KeyError for unknown tools and surfaces tool errors as a
        string prefixed with 'ERROR:'."""
        if exposed_name not in self._tool_map:
            raise KeyError(f"unknown tool {exposed_name!r}")
        server, raw = self._tool_map[exposed_name]
        session = self._sessions[server]
        result = await session.call_tool(raw, args)
        text = _render_content(result.content)
        if getattr(result, "isError", False):
            return f"ERROR: {text}"
        return text

    # ─── Path resolution ──────────────────────────────────────────────────────

    def _resolve_command(self, command: str) -> str:
        # Let configs reference the running interpreter portably.
        if command == "${PYTHON}":
            return sys.executable
        return command

    def _resolve_arg(self, arg: str) -> str:
        # Make repo-relative script paths absolute so the spawned server's cwd
        # doesn't matter.
        if arg.startswith("${PYTHON}"):
            return sys.executable
        candidate = self._root / arg
        if candidate.exists():
            return str(candidate)
        return arg


def _render_content(content: Any) -> str:
    """Flatten an MCP CallToolResult content list into plain text."""
    if content is None:
        return ""
    parts: list[str] = []
    for block in content:
        text = getattr(block, "text", None)
        if isinstance(text, str):
            parts.append(text)
        else:
            parts.append(str(block))
    return "\n".join(parts).strip()
