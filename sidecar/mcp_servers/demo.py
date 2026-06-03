"""A tiny built-in MCP server, used to exercise the tool-use pipeline without
any external setup. Speaks MCP over stdio.

Run directly (the sidecar spawns it via config.mcp.servers):
    python sidecar/mcp_servers/demo.py

The tools here are intentionally trivial and side-effect-free so they're safe
to auto-run. Real capability lives in third-party MCP servers you add in
Settings (filesystem, web search, etc.).
"""

from __future__ import annotations

import datetime as _dt

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("demo")


@mcp.tool()
def get_current_time(timezone: str = "local") -> str:
    """Return the current date and time. `timezone` is informational only;
    the clock is the host's local time."""
    now = _dt.datetime.now().astimezone()
    return now.strftime("%Y-%m-%d %H:%M:%S %Z").strip()


@mcp.tool()
def add(a: float, b: float) -> float:
    """Add two numbers and return the sum."""
    return a + b


@mcp.tool()
def echo(text: str) -> str:
    """Echo the given text back, prefixed so you can tell it came from the
    tool rather than the model."""
    return f"echo: {text}"


if __name__ == "__main__":
    mcp.run()  # stdio transport by default
