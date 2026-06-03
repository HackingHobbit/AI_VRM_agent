"""sqlite-vec long-term memory — Phase 7 stub.

Phase 7 plan:
    1. Open ~/.local/share/local-ai-assistant/memory.sqlite with `sqlite_vec`
       loaded; create a `memories` table with a `vec0` virtual column.
    2. Embed user/assistant messages with a small local model (mxbai-embed
       or similar via MLX).
    3. On each turn, retrieve top-k semantically similar memories and prepend
       to the system prompt.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Memory:
    text: str
    score: float


class VectorMemory:
    def __init__(self, db_path: str) -> None:
        self.db_path = db_path

    async def add(self, text: str) -> None:
        raise NotImplementedError("Vector memory arrives in Phase 7 (see sidecar/vector.py)")

    async def search(self, query: str, k: int = 5) -> list[Memory]:
        raise NotImplementedError("Vector memory arrives in Phase 7 (see sidecar/vector.py)")
