"""Silero VAD wrapper.

Feed 32 ms PCM16 mono frames at 16 kHz. The VAD model returns a per-frame
speech probability; we apply hysteresis (min-speech-to-open, min-silence-
to-close) so a single breath doesn't snap the state.

The model is lazy-loaded on first use to avoid paying its ~5 MB cost during
silence at startup.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np

log = logging.getLogger(__name__)

VadState = Literal["closed", "open"]

# Silero VAD v5/v6: 512-sample window at 16 kHz = 32 ms.
FRAME_SAMPLES = 512
SAMPLE_RATE = 16000


@dataclass
class VadConfig:
    threshold: float = 0.5
    # How long we need to see speech before flipping closed → open.
    min_speech_ms: int = 200
    # How long we need to see silence before flipping open → closed.
    min_silence_ms: int = 600


class SileroVAD:
    def __init__(self, config: VadConfig | None = None) -> None:
        self.config = config or VadConfig()
        self._model: Any = None
        self._torch: Any = None  # imported lazily
        self._state: VadState = "closed"
        self._silence_run = 0
        self._speech_run = 0
        self._min_speech_frames = max(
            1, self.config.min_speech_ms * SAMPLE_RATE // 1000 // FRAME_SAMPLES
        )
        self._min_silence_frames = max(
            1, self.config.min_silence_ms * SAMPLE_RATE // 1000 // FRAME_SAMPLES
        )

    @property
    def state(self) -> VadState:
        return self._state

    async def _ensure_loaded(self) -> None:
        if self._model is None:
            log.info("loading silero-vad")
            self._model, self._torch = await asyncio.to_thread(self._load_sync)

    def _load_sync(self) -> tuple[Any, Any]:
        import torch
        from silero_vad import load_silero_vad

        return load_silero_vad(onnx=True), torch

    async def process_frame(self, pcm16: bytes) -> tuple[VadState, VadState]:
        """Process one frame. Returns `(prev_state, new_state)` so the caller
        can detect transitions."""
        await self._ensure_loaded()
        prev = self._state

        i16 = np.frombuffer(pcm16, dtype=np.int16)
        if i16.size != FRAME_SAMPLES:
            return prev, self._state
        f32 = i16.astype(np.float32) / 32768.0
        prob = await asyncio.to_thread(self._infer, f32)
        is_speech = prob >= self.config.threshold
        self._step(is_speech)
        return prev, self._state

    def _step(self, is_speech: bool) -> None:
        if is_speech:
            self._speech_run += 1
            self._silence_run = 0
            if self._state == "closed" and self._speech_run >= self._min_speech_frames:
                self._state = "open"
                self._speech_run = 0
        else:
            self._silence_run += 1
            self._speech_run = 0
            if self._state == "open" and self._silence_run >= self._min_silence_frames:
                self._state = "closed"
                self._silence_run = 0

    def _infer(self, audio_f32: np.ndarray) -> float:
        t = self._torch.from_numpy(audio_f32)
        with self._torch.no_grad():
            return float(self._model(t, SAMPLE_RATE).item())

    def reset(self) -> None:
        self._state = "closed"
        self._silence_run = 0
        self._speech_run = 0
        if self._model is not None and hasattr(self._model, "reset_states"):
            try:
                self._model.reset_states()
            except Exception:  # noqa: BLE001 — best-effort
                pass
