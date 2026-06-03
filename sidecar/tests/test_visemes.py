"""Tests for the phoneme → viseme map."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from visemes import VISEMES, phoneme_to_viseme  # noqa: E402


def test_known_vowel():
    assert phoneme_to_viseme("AA") == "AA"


def test_stress_marker_stripped():
    assert phoneme_to_viseme("AA1") == "AA"
    assert phoneme_to_viseme("EH2") == "EH"
    assert phoneme_to_viseme("IY0") == "IY"


def test_lowercase_input_normalized():
    assert phoneme_to_viseme("aa1") == "AA"


def test_bilabials_collapse_to_M():
    assert phoneme_to_viseme("M") == "M"
    assert phoneme_to_viseme("B") == "M"
    assert phoneme_to_viseme("P") == "M"


def test_sibilants_collapse_to_S():
    for p in ("S", "Z", "SH", "ZH", "CH", "JH"):
        assert phoneme_to_viseme(p) == "S", p


def test_silence_maps_to_rest():
    assert phoneme_to_viseme("SIL") == "rest"
    assert phoneme_to_viseme("SP") == "rest"
    assert phoneme_to_viseme("") == "rest"


def test_unknown_phoneme_falls_back_to_rest():
    assert phoneme_to_viseme("XX") == "rest"
    assert phoneme_to_viseme("???") == "rest"


def test_all_output_visemes_are_valid():
    """Every value in the table must be a known viseme."""
    for sample in ("AA0", "AE1", "M", "B", "S", "T", "SIL", "Q"):
        assert phoneme_to_viseme(sample) in VISEMES


def test_visemes_set_contains_rest():
    assert "rest" in VISEMES
