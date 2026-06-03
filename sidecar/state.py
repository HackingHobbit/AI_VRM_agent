"""Orchestrator FSM.

States:
    idle       — nothing happening, ready to accept input.
    listening  — actively recording user audio (PTT held / VAD open).
    thinking   — LLM is generating; we may or may not be speaking yet.
    speaking   — TTS is producing audio for the avatar.

A single conversation turn proceeds:
    idle → (listening → thinking) or (idle → thinking, on typed input)
    thinking → speaking → idle

Cancel collapses any state back to idle.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Literal

State = Literal["idle", "listening", "thinking", "speaking"]

_VALID_TRANSITIONS: dict[State, frozenset[State]] = {
    "idle": frozenset({"listening", "thinking"}),
    "listening": frozenset({"thinking", "idle"}),
    "thinking": frozenset({"speaking", "idle"}),
    "speaking": frozenset({"idle", "thinking"}),  # speaking → thinking allows interleaving sentences
}


class InvalidTransition(RuntimeError):
    pass


OnChange = Callable[[State, State], Awaitable[None]]


class Fsm:
    def __init__(self, on_change: OnChange | None = None) -> None:
        self._state: State = "idle"
        self._on_change = on_change

    @property
    def state(self) -> State:
        return self._state

    async def transition(self, to: State) -> None:
        if to == self._state:
            return
        if to not in _VALID_TRANSITIONS[self._state]:
            raise InvalidTransition(f"cannot move {self._state} → {to}")
        prev = self._state
        self._state = to
        if self._on_change is not None:
            await self._on_change(prev, to)

    async def force_idle(self) -> None:
        """Cancel-style reset; bypasses the transition table."""
        if self._state == "idle":
            return
        prev = self._state
        self._state = "idle"
        if self._on_change is not None:
            await self._on_change(prev, "idle")
