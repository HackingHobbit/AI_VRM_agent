"""Kokoro TTS via mlx-audio.

Phase 2: synth one sentence at a time into PCM16 @ 24 kHz. The orchestrator
calls `synthesize(text) → bytes` and ships the result over the WS as a
`tts.sentence` event with viseme timing.

Lazy-load on first call so a sidecar that never speaks doesn't pay the
~250 MB model cost.
"""

from __future__ import annotations

import asyncio
import logging
import re
import unicodedata
from typing import Any

import numpy as np

log = logging.getLogger("sidecar.kokoro")

# Strip emoji + "other symbol" characters before TTS — misaki's G2P returns
# None for unmapped codepoints, then Kokoro crashes mid-concat. We can't
# pronounce them anyway. The regex covers the common emoji blocks; the
# category check (`So` = "Symbol, other") catches stragglers.
_EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001F5FF"  # symbols & pictographs
    "\U0001F600-\U0001F64F"  # emoticons
    "\U0001F680-\U0001F6FF"  # transport & map
    "\U0001F700-\U0001F77F"
    "\U0001F780-\U0001F7FF"
    "\U0001F800-\U0001F8FF"
    "\U0001F900-\U0001F9FF"
    "\U0001FA00-\U0001FAFF"
    "\U0001FB00-\U0001FBFF"
    "\U00002600-\U000026FF"  # misc symbols
    "\U00002700-\U000027BF"  # dingbats
    "\U0001F1E0-\U0001F1FF"  # regional indicators (flags)
    "\U0000FE00-\U0000FE0F"  # variation selectors
    "\U0000200D"             # zero-width joiner
    "]+",
    flags=re.UNICODE,
)


# Unicode → ASCII normalizations for characters misaki doesn't reliably
# pronounce. Mapping is intentionally conservative — we only touch glyphs
# that are unambiguously punctuation.
_UNICODE_NORMALIZE = str.maketrans({
    "—": "-",   # em dash
    "–": "-",   # en dash
    "−": "-",   # minus sign
    "‐": "-",   # hyphen
    "‑": "-",   # non-breaking hyphen
    "‘": "'",   # left single quote
    "’": "'",   # right single quote
    "“": '"',   # left double quote
    "”": '"',   # right double quote
    " ": " ",   # nbsp
    " ": " ",   # thin space
    "​": " ",   # zero-width space
    "…": "...",  # ellipsis  (handled separately below — str.maketrans is single-char)
})

# Strict allowlist for what makes it to misaki. Letter (any script) + digit +
# whitespace + the punctuation/symbols we know it pronounces. Anything else is
# replaced with a space so word boundaries are preserved.
_ALLOWED_RE = re.compile(
    r"[^A-Za-z0-9 \t\n\r.,!?;:\-'\"()$%&@/À-ſÑñ]",
    re.UNICODE,
)


def _sanitize_for_tts(text: str) -> str:
    """Aggressively normalize `text` so misaki's tokenizer can't trip into a
    None-phoneme state. Returns "" if nothing speakable is left."""
    out = _EMOJI_RE.sub("", text)
    out = "".join(ch for ch in out if unicodedata.category(ch) != "So")

    # Markdown emphasis / inline code — drop before normalization.
    out = re.sub(r"^[*\-+]\s+", "", out, flags=re.MULTILINE)
    out = out.replace("**", "").replace("__", "").replace("`", "")

    # Single-char Unicode → ASCII (dashes, quotes, spaces).
    out = out.translate(_UNICODE_NORMALIZE)
    out = out.replace("…", "...")  # ellipsis is multi-char on output

    # Strip everything not in the allowlist. Replace with space so adjacent
    # words don't fuse, then collapse the whitespace.
    out = _ALLOWED_RE.sub(" ", out)
    out = re.sub(r"\s+", " ", out).strip()
    return out

# Matches mlx-audio's own `Kokoro.Model.REPO_ID` default.
DEFAULT_MODEL = "prince-canuma/Kokoro-82M"
SAMPLE_RATE = 24000  # Kokoro's native output rate.


class KokoroTTS:
    def __init__(
        self,
        model_path: str = DEFAULT_MODEL,
        voice: str = "af_heart",
        speed: float = 1.0,
    ) -> None:
        self.model_path = model_path
        self.voice = voice
        self.speed = speed
        self.sample_rate = SAMPLE_RATE
        self._model: Any = None

    async def _ensure_loaded(self) -> None:
        if self._model is None:
            log.info("loading kokoro model %s", self.model_path)
            self._model = await asyncio.to_thread(self._load_sync)

    def _load_sync(self) -> Any:
        from mlx_audio.tts.utils import load_model

        return load_model(self.model_path)

    async def synthesize(self, text: str) -> bytes:
        """Synthesize `text` → PCM16 little-endian mono bytes at `sample_rate`."""
        text = _sanitize_for_tts(text)
        if not text:
            return b""
        await self._ensure_loaded()
        audio_f32 = await asyncio.to_thread(self._synth_sync, text)
        if audio_f32.size == 0:
            return b""
        i16 = np.clip(audio_f32 * 32767.0, -32768, 32767).astype(np.int16)
        log.info(
            "synthesized %.2f s of audio for %r",
            i16.size / self.sample_rate,
            text[:60],
        )
        return i16.tobytes()

    def _synth_sync(self, text: str) -> np.ndarray:
        # mlx-audio's `generate` API varies a bit between releases. It can return
        # a single result or an iterable of GenerationResult-like objects, each
        # carrying a numpy float32 `audio` field. Be defensive.
        result = self._model.generate(
            text=text,
            voice=self.voice,
            speed=self.speed,
        )
        chunks = list(_iter_audio(result))
        if not chunks:
            return np.zeros(0, dtype=np.float32)
        return np.concatenate(chunks).astype(np.float32)


def _iter_audio(result: Any):
    """Yield float32 audio arrays from whatever the model returned."""
    if result is None:
        return
    if isinstance(result, np.ndarray):
        yield result.astype(np.float32)
        return
    if hasattr(result, "audio"):
        # Single GenerationResult.
        yield _to_numpy(result.audio)
        return
    # Iterable of results.
    try:
        iterator = iter(result)
    except TypeError:
        return
    for item in iterator:
        if isinstance(item, np.ndarray):
            yield item.astype(np.float32)
        elif hasattr(item, "audio"):
            yield _to_numpy(item.audio)
        elif isinstance(item, (tuple, list)) and item:
            # Some versions yield (audio, samplerate) tuples.
            yield _to_numpy(item[0])


def _to_numpy(x: Any) -> np.ndarray:
    if isinstance(x, np.ndarray):
        return x.astype(np.float32)
    # Could be an mlx array; try .tolist or asarray.
    try:
        return np.asarray(x, dtype=np.float32)
    except Exception:  # noqa: BLE001
        return np.zeros(0, dtype=np.float32)
