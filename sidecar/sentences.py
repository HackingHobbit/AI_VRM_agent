"""Streaming sentence splitter.

The LLM emits tokens; we want to hand whole sentences to the TTS as early
as possible so the avatar can start speaking while the model is still
generating. Push partial text in; receive complete sentences out.

The splitter respects common abbreviations (Mr., Dr., e.g., i.e., etc.)
so a dot inside one doesn't trigger a premature flush.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field

# Abbreviations whose trailing dot must NOT end a sentence.
# Match case-insensitively against the last whitespace-delimited token,
# stripped of leading punctuation.
_ABBREVIATIONS: frozenset[str] = frozenset(
    s.lower()
    for s in (
        "mr.", "mrs.", "ms.", "dr.", "prof.", "sr.", "jr.",
        "st.", "mt.", "ft.", "vs.", "etc.", "e.g.", "i.e.",
        "no.", "vol.", "pp.", "p.", "fig.", "ca.", "approx.",
        "u.s.", "u.k.", "a.m.", "p.m.", "u.s.a.",
    )
)

# Terminators that close a sentence — dot, question, bang, ellipsis end-points.
_SENT_END = re.compile(r"[.!?]")


@dataclass
class SentenceSplitter:
    """Feed text in via :meth:`push`; drain complete sentences via the
    returned iterator. Anything still in the buffer is yielded by :meth:`flush`.

    `min_chars` avoids spamming the TTS with ultra-short fragments
    (we still emit them on `flush`).
    """

    min_chars: int = 4
    _buf: str = field(default="", init=False)

    def push(self, text: str) -> Iterator[str]:
        self._buf += text
        while True:
            sent = self._try_split()
            if sent is None:
                return
            yield sent

    def flush(self) -> Iterator[str]:
        """Emit whatever remains, ignoring `min_chars`."""
        tail = self._buf.strip()
        self._buf = ""
        if tail:
            yield tail

    # ─── internals ────────────────────────────────────────────────────────

    def _try_split(self) -> str | None:
        for match in _SENT_END.finditer(self._buf):
            end = match.end()
            # Collapse runs of terminators ("?!", "...") into one cut point.
            while end < len(self._buf) and self._buf[end] in ".!?":
                end += 1
            # Pull in any trailing closing quotes/parens — they belong to the
            # current sentence, not the next one.
            extended_past_close = False
            while end < len(self._buf) and self._buf[end] in "\"')]":
                end += 1
                extended_past_close = True
            # Need whitespace (or end-of-buffer waiting on more input) to
            # confirm the sentence has actually ended.
            if end >= len(self._buf):
                return None
            if not self._buf[end].isspace():
                continue
            candidate = self._buf[:end]
            # The abbreviation check only matters when a bare period closed the
            # sentence. A trailing close-quote/paren forces a real cut regardless.
            if not extended_past_close and self._ends_in_abbreviation(candidate):
                continue
            if len(candidate.strip()) < self.min_chars:
                continue
            self._buf = self._buf[end:].lstrip()
            return candidate.strip()
        return None

    @staticmethod
    def _ends_in_abbreviation(text: str) -> bool:
        tail = text.rsplit(None, 1)[-1].lower().lstrip("\"'([{")
        return tail in _ABBREVIATIONS
