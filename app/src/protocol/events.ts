// WebSocket wire protocol — mirror of sidecar/schema.py.
// Parity with the Pydantic source is verified by sidecar/tests/test_schema_parity.py.

import { z } from "zod";

// ─── Client → Server ──────────────────────────────────────────────────────────

export const HelloEvent = z.object({
  type: z.literal("hello"),
  payload: z.object({ client_version: z.string() }).strict(),
});

export const ConfigGetEvent = z.object({
  type: z.literal("config.get"),
  payload: z.object({}).strict(),
});

export const ConfigSetEvent = z.object({
  type: z.literal("config.set"),
  payload: z.object({ patch: z.record(z.string(), z.unknown()) }).strict(),
});

export const ChatInputEvent = z.object({
  type: z.literal("chat.input"),
  payload: z.object({ text: z.string() }).strict(),
});

export const VoiceStartEvent = z.object({
  type: z.literal("voice.start"),
  payload: z.object({}).strict(),
});

export const VoiceStopEvent = z.object({
  type: z.literal("voice.stop"),
  payload: z.object({}).strict(),
});

export const VoiceAudioEvent = z.object({
  type: z.literal("voice.audio"),
  payload: z
    .object({ data: z.string(), sample_rate: z.number().int() })
    .strict(),
});

export const CancelEvent = z.object({
  type: z.literal("cancel"),
  payload: z.object({}).strict(),
});

export const McpToolsListEvent = z.object({
  type: z.literal("mcp.tools.list"),
  payload: z.object({}).strict(),
});

export const McpToolApproveEvent = z.object({
  type: z.literal("mcp.tool.approve"),
  payload: z
    .object({ call_id: z.string(), approved: z.boolean() })
    .strict(),
});

export const LlmModelsListEvent = z.object({
  type: z.literal("llm.models.list"),
  payload: z.object({}).strict(),
});

export const ClientEvent = z.discriminatedUnion("type", [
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
]);
export type ClientEvent = z.infer<typeof ClientEvent>;

// ─── Server → Client ──────────────────────────────────────────────────────────

export const FsmState = z.enum(["idle", "listening", "thinking", "speaking"]);
export type FsmState = z.infer<typeof FsmState>;

export const HelloAckEvent = z.object({
  type: z.literal("hello.ack"),
  payload: z
    .object({
      server_version: z.string(),
      capabilities: z.record(z.string(), z.unknown()),
    })
    .strict(),
});

export const ConfigStateEvent = z.object({
  type: z.literal("config.state"),
  payload: z
    .object({ config: z.record(z.string(), z.unknown()) })
    .strict(),
});

export const StateChangedEvent = z.object({
  type: z.literal("state.changed"),
  payload: z.object({ state: FsmState }).strict(),
});

export const SttPartialEvent = z.object({
  type: z.literal("stt.partial"),
  payload: z.object({ text: z.string() }).strict(),
});

export const SttFinalEvent = z.object({
  type: z.literal("stt.final"),
  payload: z.object({ text: z.string() }).strict(),
});

export const LlmTokenEvent = z.object({
  type: z.literal("llm.token"),
  payload: z
    .object({ turn_id: z.string(), token: z.string() })
    .strict(),
});

export const LlmDoneEvent = z.object({
  type: z.literal("llm.done"),
  payload: z.object({ turn_id: z.string() }).strict(),
});

export const VisemeFrame = z
  .object({ viseme: z.string(), time_ms: z.number().int() })
  .strict();

export const TtsSentenceEvent = z.object({
  type: z.literal("tts.sentence"),
  payload: z
    .object({
      sentence_id: z.string(),
      text: z.string(),
      audio_b64: z.string(),
      sample_rate: z.number().int(),
      visemes: z.array(VisemeFrame),
    })
    .strict(),
});

export const TtsStartEvent = z.object({
  type: z.literal("tts.start"),
  payload: z.object({ sentence_id: z.string() }).strict(),
});

export const TtsEndEvent = z.object({
  type: z.literal("tts.end"),
  payload: z.object({ sentence_id: z.string() }).strict(),
});

export const VisemeEvent = z.object({
  type: z.literal("viseme"),
  payload: z
    .object({ viseme: z.string(), time_ms: z.number().int() })
    .strict(),
});

export const ErrorEvent = z.object({
  type: z.literal("error"),
  payload: z
    .object({ code: z.string(), message: z.string() })
    .strict(),
});

export const LlmModelsEvent = z.object({
  type: z.literal("llm.models"),
  payload: z
    .object({
      endpoint: z.string(),
      models: z.array(z.string()),
      error: z.string().nullable().optional(),
    })
    .strict(),
});

export const ToolInfo = z
  .object({
    name: z.string(),
    server: z.string(),
    description: z.string(),
    input_schema: z.record(z.string(), z.unknown()),
  })
  .strict();
export type ToolInfo = z.infer<typeof ToolInfo>;

export const McpToolsEvent = z.object({
  type: z.literal("mcp.tools"),
  payload: z
    .object({ tools: z.array(ToolInfo), blocked: z.array(z.string()) })
    .strict(),
});

export const McpToolCallEvent = z.object({
  type: z.literal("mcp.tool.call"),
  payload: z
    .object({
      call_id: z.string(),
      name: z.string(),
      args: z.record(z.string(), z.unknown()),
    })
    .strict(),
});

export const McpToolResultEvent = z.object({
  type: z.literal("mcp.tool.result"),
  payload: z
    .object({
      call_id: z.string(),
      name: z.string(),
      ok: z.boolean(),
      result: z.string(),
      error: z.string().nullable().optional(),
    })
    .strict(),
});

export const ServerEvent = z.discriminatedUnion("type", [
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
]);
export type ServerEvent = z.infer<typeof ServerEvent>;

export const CLIENT_EVENT_TYPES = [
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
] as const;

export const SERVER_EVENT_TYPES = [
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
] as const;
