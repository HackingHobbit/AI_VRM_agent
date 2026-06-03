"""LivePortrait talking-head — Phase 5 stub.

Phase 5 plan (highest-risk piece — bench early):
    1. Use the LivePortrait Apple Silicon port (`liveportrait-onnx` or
       `liveportrait-mlx` if it lands by then).
    2. Pre-extract landmarks at avatar-import time so the runtime path is
       just driving-motion → frame.
    3. Output 384 px frames @ ~15 fps (target). Resolution slider in settings.
    4. Memory pressure watchdog: if peak RSS > 19 GB, downshift to Live2D fallback.
"""

from __future__ import annotations

from pathlib import Path


class LivePortraitAvatar:
    def __init__(self, image_path: Path, target_fps: int = 15, resolution: int = 384) -> None:
        self.image_path = image_path
        self.target_fps = target_fps
        self.resolution = resolution

    async def import_avatar(self) -> dict:
        raise NotImplementedError("LivePortrait import arrives in Phase 5 (see sidecar/liveportrait.py)")

    async def render_frame(self, viseme: str, time_ms: int) -> bytes:
        raise NotImplementedError("LivePortrait render arrives in Phase 5 (see sidecar/liveportrait.py)")
