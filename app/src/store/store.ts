import { create } from "zustand";

import type { FsmState, ToolInfo } from "../protocol/events";

export interface ChatMessage {
  role: "user" | "assistant" | "tool";
  text: string;
  turnId?: string;
}

export interface ModelsState {
  endpoint: string;
  models: string[];
  error: string | null;
  loading: boolean;
}

interface AppStore {
  connected: boolean;
  serverVersion: string;
  fsmState: FsmState;
  config: Record<string, unknown>;
  messages: ChatMessage[];
  lastError: string | null;
  modelsState: ModelsState;
  currentViseme: string;
  // Live pose-editor override. When non-null, the VRM stage applies these bone
  // rotations directly (for real-time slider preview) instead of the named
  // pose from config. Cleared when the editor is closed or a pose is selected.
  liveRotations: Record<string, [number, number, number]> | null;
  // Tools discovered from connected MCP servers (from the `mcp.tools` event).
  mcpTools: ToolInfo[];

  setConnected: (v: boolean) => void;
  setServerVersion: (v: string) => void;
  setFsmState: (s: FsmState) => void;
  setConfig: (c: Record<string, unknown>) => void;
  appendUserMessage: (text: string) => void;
  appendAssistantToken: (turnId: string, token: string) => void;
  finishAssistantTurn: (turnId: string) => void;
  setError: (msg: string | null) => void;
  setModelsState: (m: ModelsState) => void;
  setModelsLoading: (loading: boolean) => void;
  setCurrentViseme: (v: string) => void;
  setLiveRotations: (
    r: Record<string, [number, number, number]> | null,
  ) => void;
  setMcpTools: (tools: ToolInfo[]) => void;
  appendToolActivity: (text: string) => void;
}

export const useStore = create<AppStore>((set) => ({
  connected: false,
  serverVersion: "",
  fsmState: "idle",
  config: {},
  messages: [],
  lastError: null,
  modelsState: { endpoint: "", models: [], error: null, loading: false },
  currentViseme: "rest",
  liveRotations: null,
  mcpTools: [],

  setConnected: (v) => set({ connected: v }),
  setServerVersion: (v) => set({ serverVersion: v }),
  setFsmState: (s) => set({ fsmState: s }),
  setConfig: (c) => set({ config: c }),
  appendUserMessage: (text) =>
    set((s) => ({ messages: [...s.messages, { role: "user", text }] })),
  appendAssistantToken: (turnId, token) =>
    set((s) => {
      const messages = s.messages.slice();
      const last = messages[messages.length - 1];
      if (last && last.role === "assistant" && last.turnId === turnId) {
        messages[messages.length - 1] = { ...last, text: last.text + token };
      } else {
        messages.push({ role: "assistant", text: token, turnId });
      }
      return { messages };
    }),
  finishAssistantTurn: () => set({}),
  setError: (msg) => set({ lastError: msg }),
  setModelsState: (m) => set({ modelsState: m }),
  setModelsLoading: (loading) =>
    set((s) => ({ modelsState: { ...s.modelsState, loading } })),
  setCurrentViseme: (v) => set({ currentViseme: v }),
  setLiveRotations: (r) => set({ liveRotations: r }),
  setMcpTools: (tools) => set({ mcpTools: tools }),
  appendToolActivity: (text) =>
    set((s) => ({ messages: [...s.messages, { role: "tool", text }] })),
}));
