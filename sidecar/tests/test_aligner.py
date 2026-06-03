"""Tests for the cheap text-driven viseme timing in `aligner.py`."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from aligner import visemes_for_text  # noqa: E402
from visemes import VISEMES  # noqa: E402


def test_empty_text_returns_empty_list():
    assert visemes_for_text("", 1000) == []


def test_zero_duration_returns_empty_list():
    assert visemes_for_text("hello", 0) == []


def test_only_punctuation_yields_rest_only():
    out = visemes_for_text("...!?", 500)
    assert out == [{"viseme": "rest", "time_ms": 0}]


def test_all_outputs_are_valid_visemes():
    out = visemes_for_text("The quick brown fox jumps.", 2000)
    for frame in out:
        assert frame["viseme"] in VISEMES


def test_frame_times_are_monotonic_and_bounded():
    out = visemes_for_text("hello world", 1234)
    times = [f["time_ms"] for f in out]
    assert times == sorted(times)
    assert times[0] == 0
    assert times[-1] <= 1234


def test_last_frame_is_rest_at_duration():
    out = visemes_for_text("hi", 500)
    last = out[-1]
    assert last["viseme"] == "rest"
    assert last["time_ms"] == 500


def test_bilabials_collapse_to_M():
    out = visemes_for_text("pop", 300)
    visemes = [f["viseme"] for f in out]
    assert "M" in visemes


def test_digraphs_recognised():
    """'sh' and 'th' should produce S and TH respectively, not S+T+H letters."""
    out = visemes_for_text("shore", 500)
    visemes = [f["viseme"] for f in out]
    assert visemes[0] == "S"
    out = visemes_for_text("thumb", 500)
    visemes = [f["viseme"] for f in out]
    assert visemes[0] == "TH"


def test_consecutive_duplicates_deduplicated():
    """'mm' should only emit one M viseme."""
    out_one = visemes_for_text("m", 200)
    out_many = visemes_for_text("mmmm", 200)
    # Strip trailing rest for the comparison.
    a = [f["viseme"] for f in out_one if f["viseme"] != "rest"]
    b = [f["viseme"] for f in out_many if f["viseme"] != "rest"]
    assert a == b == ["M"]
