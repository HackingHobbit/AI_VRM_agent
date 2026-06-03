"""WebSocket wire protocol between the Tauri renderer and the Python sidecar.

Every message is a JSON object of the form `{"type": "<event-name>", "payload": {...}}`.
This file is the single source of truth for event shapes. The TS mirror lives at
`app/src/protocol/events.ts` and parity is verified by `tests/test_schema_parity.py`.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Field


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ─── Client → Server ──────────────────────────────────────────────────────────

class HelloPayload(_Base):
    client_version: str


class HelloEvent(_Base):
    type: Literal["hello"] = "hello"
    payload: HelloPayload


class ConfigGetPayload(_Base):
    pass


class ConfigGetEvent(_Base):
    type: Literal["config.get"] = "config.get"
    payload: ConfigGetPayload = Field(default_factory=ConfigGetPayload)


class ConfigSetPayload(_Base):
    patch: dict[str, Any]


class ConfigSetEvent(_Base):
    type: Literal["config.set"] = "config.set"
    payload: ConfigSetPayload


class ChatInputPayload(_Base):
    text: str


class ChatInputEvent(_Base):
    type: Literal["chat.input"] = "chat.input"
    payload: ChatInputPayload


class VoiceStartPayload(_Base):
    pass


class VoiceStartEvent(_Base):
    type: Literal["voice.start"] = "voice.start"
    payload: VoiceStartPayload = Field(default_factory=VoiceStartPayload)


class VoiceStopPayload(_Base):
    pass


class VoiceStopEvent(_Base):
    type: Literal["voice.stop"] = "voice.stop"
    payload: VoiceStopPayload = Field(default_factory=VoiceStopPayload)


class VoiceAudioPayload(_Base):
    data: str  # base64-encoded PCM16 little-endian mono
    sample_rate: int


class VoiceAudioEvent(_Base):
    type: Literal["voice.audio"] = "voice.audio"
    payload: VoiceAudioPayload


class CancelPayload(_Base):
    pass


class CancelEvent(_Base):
    type: Literal["cancel"] = "cancel"
    payload: CancelPayload = Field(default_factory=CancelPayload)


class McpToolsListPayload(_Base):
    pass


class McpToolsListEvent(_Base):
    type: Literal["mcp.tools.list"] = "mcp.tools.list"
    payload: McpToolsListPayload = Field(default_factory=McpToolsListPayload)


class McpToolApprovePayload(_Base):
    call_id: str
    approved: bool


class McpToolApproveEvent(_Base):
    type: Literal["mcp.tool.approve"] = "mcp.tool.approve"
    payload: McpToolApprovePayload


class LlmModelsListPayload(_Base):
    pass


class LlmModelsListEvent(_Base):
    type: Literal["llm.models.list"] = "llm.models.list"
    payload: LlmModelsListPayload = Field(default_factory=LlmModelsListPayload)


# ─── Server → Client ──────────────────────────────────────────────────────────

FsmState = Literal["idle", "listening", "thinking", "speaking"]


class HelloAckPayload(_Base):
    server_version: str
    capabilities: dict[str, Any]


class HelloAckEvent(_Base):
    type: Literal["hello.ack"] = "hello.ack"
    payload: HelloAckPayload


class ConfigStatePayload(_Base):
    config: dict[str, Any]


class ConfigStateEvent(_Base):
    type: Literal["config.state"] = "config.state"
    payload: ConfigStatePayload


class StateChangedPayload(_Base):
    state: FsmState


class StateChangedEvent(_Base):
    type: Literal["state.changed"] = "state.changed"
    payload: StateChangedPayload


class SttPartialPayload(_Base):
    text: str


class SttPartialEvent(_Base):
    type: Literal["stt.partial"] = "stt.partial"
    payload: SttPartialPayload


class SttFinalPayload(_Base):
    text: str


class SttFinalEvent(_Base):
    type: Literal["stt.final"] = "stt.final"
    payload: SttFinalPayload


class LlmTokenPayload(_Base):
    turn_id: str
    token: str


class LlmTokenEvent(_Base):
    type: Literal["llm.token"] = "llm.token"
    payload: LlmTokenPayload


class LlmDonePayload(_Base):
    turn_id: str


class LlmDoneEvent(_Base):
    type: Literal["llm.done"] = "llm.done"
    payload: LlmDonePayload


class VisemeFrame(_Base):
    viseme: str
    time_ms: int


class TtsSentencePayload(_Base):
    sentence_id: str
    text: str
    audio_b64: str
    sample_rate: int
    visemes: list[VisemeFrame]


class TtsSentenceEvent(_Base):
    type: Literal["tts.sentence"] = "tts.sentence"
    payload: TtsSentencePayload


class TtsStartPayload(_Base):
    sentence_id: str


class TtsStartEvent(_Base):
    type: Literal["tts.start"] = "tts.start"
    payload: TtsStartPayload


class TtsEndPayload(_Base):
    sentence_id: str


class TtsEndEvent(_Base):
    type: Literal["tts.end"] = "tts.end"
    payload: TtsEndPayload


class VisemePayload(_Base):
    viseme: str
    time_ms: int


class VisemeEvent(_Base):
    type: Literal["viseme"] = "viseme"
    payload: VisemePayload


class ErrorPayload(_Base):
    code: str
    message: str


class ErrorEvent(_Base):
    type: Literal["error"] = "error"
    payload: ErrorPayload


class LlmModelsPayload(_Base):
    endpoint: str
    models: list[str]
    error: str | None = None  # populated when the endpoint couldn't be reached


class LlmModelsEvent(_Base):
    type: Literal["llm.models"] = "llm.models"
    payload: LlmModelsPayload


class ToolInfo(_Base):
    name: str  # exposed, namespaced: "<server>__<tool>"
    server: str
    description: str
    input_schema: dict[str, Any]


class McpToolsPayload(_Base):
    tools: list[ToolInfo]
    blocked: list[str]  # exposed names that won't auto-run


class McpToolsEvent(_Base):
    type: Literal["mcp.tools"] = "mcp.tools"
    payload: McpToolsPayload


class McpToolCallPayload(_Base):
    call_id: str
    name: str
    args: dict[str, Any]


class McpToolCallEvent(_Base):
    type: Literal["mcp.tool.call"] = "mcp.tool.call"
    payload: McpToolCallPayload


class McpToolResultPayload(_Base):
    call_id: str
    name: str
    ok: bool
    result: str
    error: str | None = None


class McpToolResultEvent(_Base):
    type: Literal["mcp.tool.result"] = "mcp.tool.result"
    payload: McpToolResultPayload


# ─── Discriminated unions ────────────────────────────────────────────────────

ClientEvent = Annotated[
    Union[
        HelloEvent,
        ConfigGetEvent,
        ConfigSetEvent,
        ChatInputEvent,
        VoiceStartEvent,
        VoiceStopEvent,
        VoiceAudioEvent,
        CancelEvent,
        McpToolsListEvent,
        McpToolApproveEvent,
        LlmModelsListEvent,
    ],
    Field(discriminator="type"),
]

ServerEvent = Annotated[
    Union[
        HelloAckEvent,
        ConfigStateEvent,
        StateChangedEvent,
        SttPartialEvent,
        SttFinalEvent,
        LlmTokenEvent,
        LlmDoneEvent,
        TtsSentenceEvent,
        TtsStartEvent,
        TtsEndEvent,
        VisemeEvent,
        ErrorEvent,
        LlmModelsEvent,
        McpToolsEvent,
        McpToolCallEvent,
        McpToolResultEvent,
    ],
    Field(discriminator="type"),
]


CLIENT_EVENT_TYPES: tuple[str, ...] = (
    "hello",
    "config.get",
    "config.set",
    "chat.input",
    "voice.start",
    "voice.stop",
    "voice.audio",
    "cancel",
    "mcp.tools.list",
    "mcp.tool.approve",
    "llm.models.list",
)

SERVER_EVENT_TYPES: tuple[str, ...] = (
    "hello.ack",
    "config.state",
    "state.changed",
    "stt.partial",
    "stt.final",
    "llm.token",
    "llm.done",
    "tts.sentence",
    "tts.start",
    "tts.end",
    "viseme",
    "error",
    "llm.models",
    "mcp.tools",
    "mcp.tool.call",
    "mcp.tool.result",
)

ALL_EVENT_TYPES: tuple[str, ...] = CLIENT_EVENT_TYPES + SERVER_EVENT_TYPES
