"""Tests for the streaming tag/control-token stripper."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from strip_tokens import TagStripper  # noqa: E402


def _drain(s: TagStripper, chunks: list[str]) -> str:
    out: list[str] = []
    for c in chunks:
        out.append(s.feed(c))
    out.append(s.flush())
    return "".join(out)


def test_passthrough_when_no_tags():
    s = TagStripper()
    assert _drain(s, ["Hello world."]) == "Hello world."


def test_strips_eos_token():
    s = TagStripper()
    assert _drain(s, ["Hello.<eos>"]) == "Hello."


def test_strips_closing_blockquote():
    s = TagStripper()
    assert _drain(s, ["Hello.</blockquote>"]) == "Hello."


def test_strips_pipe_wrapped_tokens():
    s = TagStripper()
    assert _drain(s, ["Hi.<|im_end|>"]) == "Hi."


def test_strips_start_and_end_of_turn():
    s = TagStripper()
    assert _drain(s, ["<start_of_turn>Hello<end_of_turn>"]) == "Hello"


def test_handles_tag_split_across_chunks():
    s = TagStripper()
    out = _drain(s, ["Hello </b", "lockquote><eos>"])
    assert out == "Hello "


def test_handles_pipe_tag_split_across_chunks():
    s = TagStripper()
    out = _drain(s, ["Hi <|", "im_end|>"])
    assert out == "Hi "


def test_lonely_lt_in_text_eventually_emits():
    """Math-y `<` followed by non-tag content shouldn't get held forever."""
    s = TagStripper()
    # The space after `<` rules out a tag — stripper should emit on next feed.
    out: list[str] = []
    out.append(s.feed("if a <"))
    out.append(s.feed(" b then"))
    out.append(s.flush())
    assert "".join(out) == "if a < b then"


def test_multiple_tags_in_one_chunk():
    s = TagStripper()
    out = _drain(s, ["a<eos>b</s>c"])
    assert out == "abc"


def test_flush_on_partial_tag_keeps_it_as_text():
    """If the stream ends mid-tag, treat the leftover `<x` as ordinary text."""
    s = TagStripper()
    out: list[str] = []
    out.append(s.feed("hello <fo"))
    out.append(s.flush())
    # `<fo` was never completed; flushed as-is.
    assert "".join(out) == "hello <fo"


def test_does_not_strip_unrelated_punctuation():
    s = TagStripper()
    assert _drain(s, ["price > 5 and x < y"]) == "price > 5 and x < y"


def test_streamed_eos_after_full_message():
    """The common Gemma case: model emits content, then the EOS token."""
    s = TagStripper()
    chunks = ["Sure", ", ", "I", " can", " help", ".", "<end_of_turn>"]
    out = _drain(s, chunks)
    assert out == "Sure, I can help."
