"""Cheap viseme-from-text timing.

Phase 2 placeholder until proper CTC forced alignment lands in Phase 2.5.
We map each letter of the source text to a coarse viseme (matching
`visemes.py`'s Preston-Blair set), de-duplicate consecutive identical
visemes, and distribute the resulting sequence uniformly across the
synthesized-audio duration.

Quality is mediocre — the mouth-shape sequence is right-ish, the timing
is approximate. Good enough to make the placeholder Stage circle pulse;
real avatar rigs (Phase 3+) want CTC alignment for proper lip-sync.
"""

from __future__ import annotations

from typing import Final

from visemes import VISEMES

# Letter → viseme. Multi-letter clusters ("sh", "th", "ch") are handled in
# the scan loop, not here.
_LETTER_VISEME: Final[dict[str, str]] = {
    "a": "AA", "e": "EH", "i": "IY", "o": "OW", "u": "UW", "y": "IY",
    "b": "M", "p": "M", "m": "M",
    "f": "F", "v": "F",
    "s": "S", "z": "S", "c": "S", "j": "S", "x": "S",
    "t": "T", "d": "T", "n": "T", "k": "T", "g": "T", "q": "T", "h": "T",
    "l": "L",
    "r": "R", "w": "R",
}


def visemes_for_text(text: str, duration_ms: int) -> list[dict[str, int | str]]:
    """Return a list of `{viseme, time_ms}` dicts spanning `[0, duration_ms]`."""
    if not text or duration_ms <= 0:
        return []

    seq = _letters_to_visemes(text)
    if not seq:
        return [{"viseme": "rest", "time_ms": 0}]

    # De-duplicate consecutive identical visemes.
    deduped: list[str] = [seq[0]]
    for v in seq[1:]:
        if v != deduped[-1]:
            deduped.append(v)

    # Distribute uniformly across the duration.
    step = duration_ms / len(deduped)
    out: list[dict[str, int | str]] = [
        {"viseme": v, "time_ms": int(round(i * step))}
        for i, v in enumerate(deduped)
    ]
    # Close on rest at the end.
    out.append({"viseme": "rest", "time_ms": int(duration_ms)})
    return out


def _letters_to_visemes(text: str) -> list[str]:
    """Scan `text` left-to-right, emitting visemes. Recognises common
    multi-letter clusters (sh, th, ch, ph, wh) before falling back to
    the single-letter map."""
    text = text.lower()
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        # Multi-letter clusters.
        if i + 1 < n:
            pair = text[i : i + 2]
            if pair in ("sh", "ch"):
                out.append("S")
                i += 2
                continue
            if pair == "th":
                out.append("TH")
                i += 2
                continue
            if pair == "ph":
                out.append("F")
                i += 2
                continue
            if pair == "wh":
                out.append("R")
                i += 2
                continue
        if ch.isalpha():
            v = _LETTER_VISEME.get(ch)
            if v is not None:
                out.append(v)
            else:
                out.append("rest")
        i += 1
    return out


# Validate at import time that every emitted viseme is in the canonical set.
assert all(v in VISEMES for v in _LETTER_VISEME.values())
