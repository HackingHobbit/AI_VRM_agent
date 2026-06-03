"""Streaming filter that strips LLM control tokens and tag-shaped artefacts.

Some OpenAI-compatible servers leak the model's stop tokens (`<eos>`,
`</s>`, `<|im_end|>`, `<end_of_turn>`, …) and Claude-style XML wrappers
(`<thinking>`, `</blockquote>`) into the streamed output. We want neither
displayed in the chat panel nor read aloud by the TTS.

The class handles the tricky bit: tags can be split across streaming
chunks (`"<b"` arrives, then `"lockquote>"`), so we hold back any text
that *might* be the start of a tag until we know.
"""

from __future__ import annotations

import re

# Matches a complete tag-shaped artefact. Catches:
#   <eos>, </s>, <|endoftext|>, <|im_end|>, <start_of_turn>,
#   </blockquote>, </response>, <thinking>, </thinking>
_FULL_TAG = re.compile(r"<\|?/?[A-Za-z_][A-Za-z0-9_.\-]*\|?>")

# Matches a *potentially* incomplete tag at the end of a buffer — the
# start of one that hasn't finished arriving yet. We hold back anything
# matching this so the next chunk can complete it.
_PARTIAL_TAG = re.compile(r"<\|?/?[A-Za-z_]?[A-Za-z0-9_.\-]*\|?$")


class TagStripper:
    """Feed streamed text in via :meth:`feed`; receive cleaned text out.
    Anything still pending at end-of-stream is yielded by :meth:`flush`."""

    def __init__(self) -> None:
        self._buf = ""

    def feed(self, chunk: str) -> str:
        self._buf += chunk
        # Remove any complete tags first.
        self._buf = _FULL_TAG.sub("", self._buf)
        # Hold back a possibly-truncated tag at the tail so the next chunk
        # has a chance to finish it.
        match = _PARTIAL_TAG.search(self._buf)
        if match is None:
            out, self._buf = self._buf, ""
            return out
        out = self._buf[: match.start()]
        self._buf = self._buf[match.start() :]
        return out

    def flush(self) -> str:
        """End-of-stream: scrub any remaining complete tags and emit the rest.
        A lonely `<` at end of stream is kept (it was likely real text)."""
        result = _FULL_TAG.sub("", self._buf)
        self._buf = ""
        return result
