"""Tests for the VAD hysteresis state machine.

The Silero model itself is heavy — we don't load it here. Instead we drive
the lower-level `_step(is_speech)` directly to verify open/closed transitions.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from vad import FRAME_SAMPLES, SAMPLE_RATE, SileroVAD, VadConfig  # noqa: E402


def _frames_for_ms(ms: int) -> int:
    return max(1, ms * SAMPLE_RATE // 1000 // FRAME_SAMPLES)


def test_starts_closed():
    v = SileroVAD()
    assert v.state == "closed"


def test_one_speech_frame_below_threshold_keeps_closed():
    # 200ms min_speech with 32ms frames → ~6 frames required.
    v = SileroVAD(VadConfig(min_speech_ms=200, min_silence_ms=200))
    v._step(True)
    assert v.state == "closed"


def test_enough_speech_opens_state():
    v = SileroVAD(VadConfig(min_speech_ms=200, min_silence_ms=200))
    for _ in range(_frames_for_ms(200) + 1):
        v._step(True)
    assert v.state == "open"


def test_silence_below_threshold_keeps_open():
    v = SileroVAD(VadConfig(min_speech_ms=64, min_silence_ms=200))
    for _ in range(_frames_for_ms(64) + 1):
        v._step(True)
    assert v.state == "open"
    # A short silence shouldn't close.
    v._step(False)
    assert v.state == "open"


def test_enough_silence_closes_state():
    v = SileroVAD(VadConfig(min_speech_ms=64, min_silence_ms=200))
    for _ in range(_frames_for_ms(64) + 1):
        v._step(True)
    for _ in range(_frames_for_ms(200) + 1):
        v._step(False)
    assert v.state == "closed"


def test_speech_run_resets_on_silence():
    """A few speech frames followed by silence shouldn't accumulate
    toward the next opening — the run must restart from zero."""
    v = SileroVAD(VadConfig(min_speech_ms=200, min_silence_ms=64))
    n = _frames_for_ms(200)
    # Speak for n-1 frames (just shy of opening).
    for _ in range(n - 1):
        v._step(True)
    assert v.state == "closed"
    # Insert a silence — speech run should reset.
    v._step(False)
    # Now speak for n-1 frames again; still shouldn't open.
    for _ in range(n - 1):
        v._step(True)
    assert v.state == "closed"


def test_reset_clears_state():
    v = SileroVAD(VadConfig(min_speech_ms=64, min_silence_ms=64))
    for _ in range(_frames_for_ms(64) + 1):
        v._step(True)
    assert v.state == "open"
    v.reset()
    assert v.state == "closed"


def test_min_speech_and_silence_floor_at_one_frame():
    """Tiny ms values should still round up to at least one frame."""
    v = SileroVAD(VadConfig(min_speech_ms=1, min_silence_ms=1))
    assert v._min_speech_frames >= 1
    assert v._min_silence_frames >= 1
