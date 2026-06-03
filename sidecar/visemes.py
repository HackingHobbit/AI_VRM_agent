"""Phoneme → viseme mapping used for lip-sync.

We use the Preston Blair viseme set (industry standard for Live2D and many
3D rigs) with a `rest` viseme for silence. Phonemes come from the CTC forced
aligner output, which uses ARPABET-style symbols. Stress markers (the trailing
digits on ARPABET vowels, e.g. AA0/AA1/AA2) are stripped before lookup.
"""

from __future__ import annotations

from typing import Final

# Preston Blair viseme set + rest.
VISEMES: Final[frozenset[str]] = frozenset(
    {
        "AA",   # open vowels: ah / aa / father
        "AE",   # cat / hat
        "AH",   # bus / cup
        "AO",   # caught / lawn
        "EH",   # bed / get
        "EY",   # bay / day
        "ER",   # bird / her
        "IH",   # bit / sit
        "IY",   # beat / see
        "OW",   # boat / go
        "OY",   # boy / coin
        "UH",   # book / put
        "UW",   # boot / blue
        "L",    # liquid L
        "R",    # liquid R (also covers W glide visually)
        "M",    # bilabial closed: M / B / P
        "F",    # labio-dental: F / V
        "TH",   # interdental: TH / DH
        "S",    # sibilant: S / Z / SH / ZH / CH / JH
        "T",    # alveolar: T / D / N / K / G / NG / Y / HH
        "rest", # silence / pause
    }
)

# ARPABET phoneme → viseme.
_PHONEME_TO_VISEME: Final[dict[str, str]] = {
    # Vowels (stress-stripped).
    "AA": "AA", "AE": "AE", "AH": "AH", "AO": "AO",
    "AW": "AA", "AY": "AA",
    "EH": "EH", "EY": "EY", "ER": "ER",
    "IH": "IH", "IY": "IY",
    "OW": "OW", "OY": "OY",
    "UH": "UH", "UW": "UW",
    # Liquids / glides.
    "L": "L", "R": "R", "W": "R", "Y": "T",
    # Bilabials.
    "M": "M", "B": "M", "P": "M",
    # Labio-dentals.
    "F": "F", "V": "F",
    # Interdentals.
    "TH": "TH", "DH": "TH",
    # Sibilants & affricates.
    "S": "S", "Z": "S", "SH": "S", "ZH": "S",
    "CH": "S", "JH": "S",
    # Alveolar stops & nasals & velars.
    "T": "T", "D": "T", "N": "T",
    "K": "T", "G": "T", "NG": "T",
    "HH": "T",
    # Silence.
    "SIL": "rest", "SP": "rest", "": "rest",
}


def phoneme_to_viseme(phoneme: str) -> str:
    """Look up a viseme for an ARPABET phoneme. Stress digits are stripped.
    Unknown phonemes fall back to `rest` rather than raising — this keeps
    lip-sync robust against aligner quirks.
    """
    if not phoneme:
        return "rest"
    # Strip ARPABET stress marker (trailing digit).
    cleaned = phoneme.rstrip("0123456789").upper()
    return _PHONEME_TO_VISEME.get(cleaned, "rest")
