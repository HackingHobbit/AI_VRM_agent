"""Tests for the TTS text sanitizer.

Doesn't load Kokoro — just exercises the helper that strips characters
misaki/Kokoro can't pronounce so we don't crash mid-sentence.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from kokoro import _sanitize_for_tts  # noqa: E402


def test_plain_text_passes_through():
    assert _sanitize_for_tts("Hello world.") == "Hello world."


def test_strips_basic_emoji():
    assert _sanitize_for_tts("Hello 👋 world") == "Hello world"


def test_strips_compound_emoji_with_zwj():
    # Family emoji uses zero-width joiners.
    src = "Hi 👨‍👩‍👧 there!"
    assert _sanitize_for_tts(src) == "Hi there!"


def test_strips_misc_symbols():
    assert _sanitize_for_tts("nice ✨ work ☀️") == "nice work"


def test_strips_dingbats_and_flags():
    assert _sanitize_for_tts("hi ✂ from 🇺🇸") == "hi from"


def test_strips_other_symbol_category():
    # ♔ is U+2654 — "Symbol, other" category, outside the emoji regex range above.
    assert _sanitize_for_tts("king ♔ moves") == "king moves"


def test_collapses_whitespace_left_by_stripping():
    assert _sanitize_for_tts("a 👍 👍 👍 b") == "a b"


def test_all_emoji_yields_empty():
    assert _sanitize_for_tts("👋👋👋") == ""


def test_punctuation_is_preserved():
    assert _sanitize_for_tts("Wait... really?!") == "Wait... really?!"


def test_currency_and_accented_letters_preserved():
    # Currency symbols are "Symbol, currency" (Sc), not "Symbol, other".
    # Accented letters are Letters, also untouched.
    assert _sanitize_for_tts("Café costs $5.") == "Café costs $5."
