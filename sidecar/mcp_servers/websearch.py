"""Web search + fetch MCP server, backed by a local SearXNG instance.

Exposes two tools over stdio:
  • search(query, num_results) — query SearXNG's JSON API.
  • fetch(url, max_chars)      — download a page and return readable text.

SearXNG's base URL comes from the SEARXNG_URL env var (set in
config.mcp.servers), defaulting to http://localhost:8080.

NOTE: SearXNG must have the JSON output format enabled. In its settings.yml:
    search:
      formats:
        - html
        - json
Otherwise the `search` tool gets an HTTP 403 and returns a hint to enable it.
"""

from __future__ import annotations

import os
import re
from html.parser import HTMLParser

import httpx
from mcp.server.fastmcp import FastMCP

SEARXNG_URL = os.environ.get("SEARXNG_URL", "http://localhost:8080").rstrip("/")
_UA = "Mozilla/5.0 (Macintosh; local-ai-assistant) AppleWebKit/537.36"

mcp = FastMCP("web")


@mcp.tool()
async def search(query: str, num_results: int = 5) -> str:
    """Search the web for up-to-date information via a local SearXNG instance.
    Returns a numbered list of results, each with title, URL, and a snippet.
    Use this when you need current facts, news, or anything you don't know."""
    num_results = max(1, min(int(num_results), 10))
    params = {"q": query, "format": "json"}
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                f"{SEARXNG_URL}/search", params=params, headers={"User-Agent": _UA}
            )
            if resp.status_code == 403:
                return (
                    "ERROR: SearXNG returned 403 for a JSON request. Enable the "
                    "JSON format in its settings.yml (search.formats: [html, json]) "
                    "and restart SearXNG."
                )
            resp.raise_for_status()
            data = resp.json()
    except httpx.HTTPError as exc:
        return f"ERROR: could not reach SearXNG at {SEARXNG_URL}: {exc}"

    results = (data.get("results") or [])[:num_results]
    if not results:
        return f"No results for {query!r}."

    blocks = []
    for i, r in enumerate(results, 1):
        title = (r.get("title") or "").strip()
        url = (r.get("url") or "").strip()
        snippet = (r.get("content") or "").strip()
        blocks.append(f"{i}. {title}\n   {url}\n   {snippet}".rstrip())
    return "\n\n".join(blocks)


@mcp.tool()
async def fetch(url: str, max_chars: int = 4000) -> str:
    """Fetch a web page (or text resource) and return its readable text content
    with HTML stripped, truncated to `max_chars`. Use after `search` to read a
    specific result in full."""
    max_chars = max(200, min(int(max_chars), 20000))
    try:
        async with httpx.AsyncClient(
            timeout=20.0, follow_redirects=True, headers={"User-Agent": _UA}
        ) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            ctype = resp.headers.get("content-type", "")
            body = resp.text
    except httpx.HTTPError as exc:
        return f"ERROR: could not fetch {url}: {exc}"

    looks_html = "html" in ctype.lower() or body.lstrip()[:1] == "<"
    text = _html_to_text(body) if looks_html else body
    text = text.strip()
    if not text:
        return "(no extractable text)"
    if len(text) > max_chars:
        text = text[:max_chars].rstrip() + " …[truncated]"
    return text


class _TextExtractor(HTMLParser):
    """Collect visible text, skipping script/style/head content."""

    _SKIP = {"script", "style", "noscript", "head", "template"}

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs) -> None:  # noqa: ANN001
        if tag in self._SKIP:
            self._skip_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in self._SKIP and self._skip_depth > 0:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            chunk = data.strip()
            if chunk:
                self.parts.append(chunk)


def _html_to_text(html: str) -> str:
    parser = _TextExtractor()
    try:
        parser.feed(html)
    except Exception:  # noqa: BLE001 — never let malformed HTML kill the tool
        pass
    text = " ".join(parser.parts)
    return re.sub(r"[ \t]{2,}", " ", text)


if __name__ == "__main__":
    mcp.run()
