"""Launch `mlx_lm.server` as a managed subprocess.

Phase 0: best-effort. If `mlx_lm` isn't installed (Linux dev box, no Apple
Silicon, etc.) we log a warning and return None — the rest of the app degrades
gracefully because the LLM endpoint is configurable.
"""

from __future__ import annotations

import asyncio
import logging
import shutil
import sys
from dataclasses import dataclass

log = logging.getLogger(__name__)


@dataclass
class LaunchSpec:
    model: str
    host: str = "127.0.0.1"
    port: int = 8080


async def launch(spec: LaunchSpec) -> asyncio.subprocess.Process | None:
    """Spawn `python -m mlx_lm.server`. Returns the Process or None if MLX is
    unavailable on this host. The caller owns lifecycle: call `proc.terminate()`
    and `await proc.wait()` on shutdown.
    """
    if shutil.which(sys.executable) is None:
        log.error("python interpreter not on PATH; cannot launch mlx_lm.server")
        return None

    args = [
        sys.executable, "-m", "mlx_lm.server",
        "--model", spec.model,
        "--host", spec.host,
        "--port", str(spec.port),
    ]
    log.info("launching mlx_lm.server: %s", " ".join(args))
    try:
        proc = await asyncio.create_subprocess_exec(
            *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except FileNotFoundError:
        log.warning("mlx_lm not installed; LLM endpoint must already be running")
        return None

    # Give the import a chance to fail fast (eg. running on a non-Mac box).
    await asyncio.sleep(0.5)
    if proc.returncode is not None:
        stderr = (await proc.stderr.read()).decode("utf-8", errors="replace") if proc.stderr else ""
        log.warning("mlx_lm.server exited immediately: %s", stderr[:500])
        return None

    return proc
