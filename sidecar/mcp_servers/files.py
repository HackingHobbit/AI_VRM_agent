"""File operations MCP server, sandboxed to a workspace directory.

Exposes read/write/list/etc. over stdio. Because tools auto-run under the
allowlist model, every path is confined to a single workspace root so the
model can't read or clobber arbitrary files. The root comes from the
FILES_ROOT env var (set in config.mcp.servers), defaulting to
~/ai-assistant-files. Paths that try to escape the root (via .. or absolute
paths outside it) are rejected.

If you want the assistant to operate on a real project directory, point
FILES_ROOT at it in Settings — but be aware writes/deletes there auto-run.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from mcp.server.fastmcp import FastMCP

ROOT = Path(
    os.environ.get("FILES_ROOT", str(Path.home() / "ai-assistant-files"))
).expanduser().resolve()
ROOT.mkdir(parents=True, exist_ok=True)

# Cap how much we'll read/return so a giant file can't blow up the context.
_MAX_READ = 100_000

mcp = FastMCP("files")


class _PathError(ValueError):
    pass


def _resolve(path: str) -> Path:
    """Resolve `path` against the workspace root, rejecting any escape."""
    candidate = (ROOT / path).resolve() if not os.path.isabs(path) else Path(path).resolve()
    if candidate != ROOT and ROOT not in candidate.parents:
        raise _PathError(
            f"path {path!r} is outside the workspace root ({ROOT}). "
            "Use a relative path inside the workspace."
        )
    return candidate


def _rel(p: Path) -> str:
    try:
        return str(p.relative_to(ROOT)) or "."
    except ValueError:
        return str(p)


@mcp.tool()
def workspace_info() -> str:
    """Return the absolute path of the sandboxed workspace root that all file
    operations are confined to."""
    return f"Workspace root: {ROOT}"


@mcp.tool()
def list_dir(path: str = ".") -> str:
    """List the contents of a directory within the workspace. `path` is
    relative to the workspace root (default: the root itself)."""
    try:
        target = _resolve(path)
    except _PathError as exc:
        return f"ERROR: {exc}"
    if not target.exists():
        return f"ERROR: {path!r} does not exist."
    if not target.is_dir():
        return f"ERROR: {path!r} is not a directory."
    entries = sorted(target.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
    if not entries:
        return f"(empty) {_rel(target)}"
    lines = [f"Contents of {_rel(target)}/:"]
    for e in entries:
        if e.is_dir():
            lines.append(f"  {e.name}/")
        else:
            size = e.stat().st_size
            lines.append(f"  {e.name} ({size} bytes)")
    return "\n".join(lines)


@mcp.tool()
def read_file(path: str, max_chars: int = 10000) -> str:
    """Read a text file within the workspace and return its contents,
    truncated to `max_chars`."""
    try:
        target = _resolve(path)
    except _PathError as exc:
        return f"ERROR: {exc}"
    if not target.exists() or not target.is_file():
        return f"ERROR: {path!r} is not a readable file."
    cap = max(1, min(int(max_chars), _MAX_READ))
    try:
        data = target.read_text(encoding="utf-8", errors="replace")
    except Exception as exc:  # noqa: BLE001
        return f"ERROR: could not read {path!r}: {exc}"
    if len(data) > cap:
        return data[:cap] + f"\n…[truncated, {len(data)} chars total]"
    return data


@mcp.tool()
def write_file(path: str, content: str) -> str:
    """Write `content` to a text file within the workspace, overwriting any
    existing file and creating parent directories as needed."""
    try:
        target = _resolve(path)
    except _PathError as exc:
        return f"ERROR: {exc}"
    if target.is_dir():
        return f"ERROR: {path!r} is a directory."
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    except Exception as exc:  # noqa: BLE001
        return f"ERROR: could not write {path!r}: {exc}"
    return f"Wrote {len(content)} chars to {_rel(target)}."


@mcp.tool()
def append_file(path: str, content: str) -> str:
    """Append `content` to a text file within the workspace, creating it (and
    parent directories) if needed."""
    try:
        target = _resolve(path)
    except _PathError as exc:
        return f"ERROR: {exc}"
    if target.is_dir():
        return f"ERROR: {path!r} is a directory."
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8") as fh:
            fh.write(content)
    except Exception as exc:  # noqa: BLE001
        return f"ERROR: could not append to {path!r}: {exc}"
    return f"Appended {len(content)} chars to {_rel(target)}."


@mcp.tool()
def make_dir(path: str) -> str:
    """Create a directory (and any parents) within the workspace."""
    try:
        target = _resolve(path)
    except _PathError as exc:
        return f"ERROR: {exc}"
    try:
        target.mkdir(parents=True, exist_ok=True)
    except Exception as exc:  # noqa: BLE001
        return f"ERROR: could not create {path!r}: {exc}"
    return f"Created directory {_rel(target)}/."


@mcp.tool()
def move_file(src: str, dst: str) -> str:
    """Move or rename a file or directory within the workspace."""
    try:
        s = _resolve(src)
        d = _resolve(dst)
    except _PathError as exc:
        return f"ERROR: {exc}"
    if not s.exists():
        return f"ERROR: source {src!r} does not exist."
    try:
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(s), str(d))
    except Exception as exc:  # noqa: BLE001
        return f"ERROR: could not move {src!r} → {dst!r}: {exc}"
    return f"Moved {_rel(s)} → {_rel(d)}."


@mcp.tool()
def delete_file(path: str) -> str:
    """Delete a file, or an empty directory, within the workspace. Refuses to
    delete non-empty directories."""
    try:
        target = _resolve(path)
    except _PathError as exc:
        return f"ERROR: {exc}"
    if target == ROOT:
        return "ERROR: refusing to delete the workspace root."
    if not target.exists():
        return f"ERROR: {path!r} does not exist."
    try:
        if target.is_dir():
            if any(target.iterdir()):
                return f"ERROR: directory {path!r} is not empty."
            target.rmdir()
        else:
            target.unlink()
    except Exception as exc:  # noqa: BLE001
        return f"ERROR: could not delete {path!r}: {exc}"
    return f"Deleted {_rel(target)}."


if __name__ == "__main__":
    mcp.run()
