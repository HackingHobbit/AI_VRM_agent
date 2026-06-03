"""mlx-whisper STT wrapper.

Lazy import so a cold sidecar isn't holding ~1 GB during silence. The first
transcribe() call pays the model-load cost (~1-2 s on M4); subsequent calls
reuse the cached weights.
"""

from __future__ import annotations

import asyncio
import logging

import numpy as np

log = logging.getLogger("sidecar.whisper")


class WhisperSTT:
    def __init__(self, model: str = "mlx-community/whisper-small-mlx") -> None:
        self.model = model

    async def transcribe(
        self,
        pcm16: bytes,
        sample_rate: int = 16000,
        language: str | None = "en",
    ) -> str:
        """Transcribe a chunk of PCM16 mono audio. Returns stripped text."""
        if not pcm16:
            return ""
        i16 = np.frombuffer(pcm16, dtype=np.int16)
        f32 = i16.astype(np.float32) / 32768.0
        duration_s = f32.size / max(1, sample_rate)
        log.info(
            "transcribing %d samples (%.2f s @ %d Hz) with %s",
            f32.size,
            duration_s,
            sample_rate,
            self.model,
        )
        if sample_rate != 16000:
            f32 = resample_polyphase(f32, sample_rate, 16000)
        text = await asyncio.to_thread(self._transcribe_sync, f32, language)
        log.info("transcribed %r", text[:120])
        return text

    def _transcribe_sync(self, audio: np.ndarray, language: str | None) -> str:
        import mlx_whisper

        result = mlx_whisper.transcribe(
            audio,
            path_or_hf_repo=self.model,
            language=language,
            verbose=False,
        )
        return result["text"].strip()


def resample_linear(audio: np.ndarray, src_sr: int, dst_sr: int) -> np.ndarray:
    """Linear-interp resample. Crude but cheap; kept for tests and as a
    fallback if scipy is unavailable. Adequate for VAD but loses quality
    for Whisper compared to polyphase."""
    if src_sr == dst_sr:
        return audio
    if audio.size == 0:
        return audio
    new_len = max(1, int(round(audio.size * dst_sr / src_sr)))
    src_idx = np.linspace(0.0, audio.size - 1.0, num=new_len, dtype=np.float64)
    return np.interp(src_idx, np.arange(audio.size, dtype=np.float64), audio).astype(
        np.float32
    )


def resample_polyphase(audio: np.ndarray, src_sr: int, dst_sr: int) -> np.ndarray:
    """Higher-quality polyphase resample via `scipy.signal.resample_poly`.
    Falls back to linear interp if scipy isn't installed."""
    if src_sr == dst_sr:
        return audio
    if audio.size == 0:
        return audio
    try:
        from math import gcd

        from scipy.signal import resample_poly
    except ImportError:
        return resample_linear(audio, src_sr, dst_sr)
    g = gcd(src_sr, dst_sr)
    up = dst_sr // g
    down = src_sr // g
    return resample_poly(audio, up, down).astype(np.float32)
