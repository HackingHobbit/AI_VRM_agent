"""Tests for the streaming sentence splitter."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sentences import SentenceSplitter  # noqa: E402


def _drain(splitter: SentenceSplitter, chunks: list[str]) -> list[str]:
    out: list[str] = []
    for chunk in chunks:
        out.extend(splitter.push(chunk))
    out.extend(splitter.flush())
    return out


def test_single_sentence_flushed_on_terminator():
    s = SentenceSplitter()
    out = _drain(s, ["Hello world. "])
    assert out == ["Hello world."]


def test_multiple_sentences_in_one_push():
    s = SentenceSplitter()
    out = _drain(s, ["Hi there. How are you? Fine!"])
    assert out == ["Hi there.", "How are you?", "Fine!"]


def test_streaming_split_across_chunks():
    s = SentenceSplitter()
    out: list[str] = []
    for chunk in ["The ", "cat ", "sat. ", "It purred."]:
        out.extend(s.push(chunk))
    out.extend(s.flush())
    assert out == ["The cat sat.", "It purred."]


def test_abbreviation_not_split():
    s = SentenceSplitter()
    out = _drain(s, ["Dr. Smith arrived. He smiled."])
    assert out == ["Dr. Smith arrived.", "He smiled."]


def test_multiple_abbreviations_in_row():
    s = SentenceSplitter()
    out = _drain(s, ["See e.g. Mr. Jones. He waved."])
    assert out == ["See e.g. Mr. Jones.", "He waved."]


def test_ellipsis_treated_as_one_break():
    s = SentenceSplitter()
    out = _drain(s, ["Well... I guess so. Right?"])
    assert out == ["Well...", "I guess so.", "Right?"]


def test_short_fragment_below_min_chars_held_until_flush():
    s = SentenceSplitter(min_chars=6)
    out: list[str] = []
    out.extend(s.push("Hi! "))
    # "Hi!" is below min_chars=6, so it doesn't emit during streaming.
    assert out == []
    out.extend(s.push("Hello world."))
    out.extend(s.flush())
    # On flush we get the full buffered content as one sentence.
    assert out == ["Hi! Hello world."]


def test_flush_emits_unfinished_buffer():
    s = SentenceSplitter()
    out: list[str] = []
    out.extend(s.push("This has no terminator"))
    out.extend(s.flush())
    assert out == ["This has no terminator"]


def test_flush_on_empty_buffer_yields_nothing():
    s = SentenceSplitter()
    out = _drain(s, [])
    assert out == []


def test_punctuation_followed_by_quote_or_paren():
    s = SentenceSplitter()
    out = _drain(s, ['"Hello." She said. (Then left.) Done.'])
    assert out == ['"Hello."', "She said.", "(Then left.)", "Done."]


def test_question_followed_by_bang():
    s = SentenceSplitter()
    out = _drain(s, ["Really?! Yes. "])
    assert out == ["Really?!", "Yes."]


def test_url_does_not_break_mid_sentence():
    s = SentenceSplitter()
    # We don't have full URL handling, but the dot before TLD is followed
    # by a non-space, so it shouldn't break.
    out = _drain(s, ["Visit https://example.com please. Thanks."])
    assert out == ["Visit https://example.com please.", "Thanks."]
