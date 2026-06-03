"""Tests for `whisper.resample_linear` — the only audio helper that doesn't
need a model. mlx-whisper itself is tested manually."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from whisper import resample_linear  # noqa: E402


def test_passthrough_when_rates_match():
    x = np.linspace(-1.0, 1.0, 100, dtype=np.float32)
    y = resample_linear(x, 16000, 16000)
    assert y is x or np.allclose(y, x)


def test_empty_audio_returns_empty():
    out = resample_linear(np.array([], dtype=np.float32), 48000, 16000)
    assert out.size == 0


def test_downsample_length_correct_within_one_sample():
    x = np.zeros(48000, dtype=np.float32)  # 1 s @ 48k
    y = resample_linear(x, 48000, 16000)
    assert abs(y.size - 16000) <= 1, y.size


def test_upsample_length_correct_within_one_sample():
    x = np.zeros(8000, dtype=np.float32)  # 1 s @ 8k
    y = resample_linear(x, 8000, 16000)
    assert abs(y.size - 16000) <= 1, y.size


def test_preserves_dc_offset():
    x = np.full(48000, 0.5, dtype=np.float32)
    y = resample_linear(x, 48000, 16000)
    assert np.allclose(y, 0.5, atol=1e-6)


def test_returns_float32():
    x = np.zeros(48000, dtype=np.float32)
    y = resample_linear(x, 48000, 16000)
    assert y.dtype == np.float32


def test_preserves_sinusoid_roughly():
    """Resampling a slow sine wave should round-trip (downsample then up)
    with low error — sanity check that we're not destroying the signal."""
    sr_src = 48000
    sr_dst = 16000
    t = np.arange(sr_src, dtype=np.float32) / sr_src  # 1 second
    x = np.sin(2 * np.pi * 100 * t).astype(np.float32)  # 100 Hz
    y = resample_linear(x, sr_src, sr_dst)
    z = resample_linear(y, sr_dst, sr_src)
    # Trim end (linear interp boundary) and compare in the middle.
    mid = slice(2000, -2000)
    err = float(np.mean(np.abs(x[mid] - z[mid])))
    assert err < 0.05, f"round-trip error too high: {err}"
