"""Verify the Pydantic and Zod sides of the wire protocol agree on event names.

This is a string-level parity check — it doesn't verify field-level types,
just that the union of event names is identical and that every event present
in one side exists in the other. Run this in CI to catch drift.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from schema import ALL_EVENT_TYPES  # noqa: E402

EVENTS_TS = Path(__file__).resolve().parents[2] / "app" / "src" / "protocol" / "events.ts"


def _ts_event_types() -> set[str]:
    text = EVENTS_TS.read_text(encoding="utf-8")
    # Match `z.literal("foo.bar")` — that's the discriminator in every event.
    return set(re.findall(r'z\.literal\("([^"]+)"\)', text))


def test_events_ts_exists():
    assert EVENTS_TS.exists(), f"missing {EVENTS_TS}"


def test_event_name_parity():
    ts_types = _ts_event_types()
    py_types = set(ALL_EVENT_TYPES)
    only_py = py_types - ts_types
    only_ts = ts_types - py_types
    assert not only_py, f"Defined in schema.py but not events.ts: {sorted(only_py)}"
    assert not only_ts, f"Defined in events.ts but not schema.py: {sorted(only_ts)}"


def test_total_count_is_27():
    assert len(ALL_EVENT_TYPES) == 27, (
        f"expected 27 wire event types, got {len(ALL_EVENT_TYPES)}"
    )
