import { useEffect, useRef, useState } from "react";

import { Stage } from "./avatar/Stage";
import { useStore } from "./store/store";
import { Chat } from "./ui/Chat";
import { PoseEditor } from "./ui/PoseEditor";
import { Settings } from "./ui/Settings";
import { AudioPlayer } from "./ws/audio-player";
import { WsClient } from "./ws/client";

const WS_URL = "ws://127.0.0.1:17872/ws";

type Tab = "chat" | "settings" | "pose";

export function App() {
  const [tab, setTab] = useState<Tab>("chat");
  const clientRef = useRef<WsClient | null>(null);
  const audioRef = useRef<AudioPlayer | null>(null);

  const connected = useStore((s) => s.connected);
  const fsmState = useStore((s) => s.fsmState);

  useEffect(() => {
    const s = useStore.getState();
    const audio = new AudioPlayer();
    audio.setOnViseme((v) => useStore.getState().setCurrentViseme(v));
    audioRef.current = audio;

    const client = new WsClient(
      WS_URL,
      (evt) => {
        switch (evt.type) {
          case "hello.ack":
            s.setServerVersion(evt.payload.server_version);
            break;
          case "config.state":
            s.setConfig(evt.payload.config);
            break;
          case "state.changed":
            s.setFsmState(evt.payload.state);
            break;
          case "llm.token":
            s.appendAssistantToken(evt.payload.turn_id, evt.payload.token);
            break;
          case "llm.done":
            s.finishAssistantTurn(evt.payload.turn_id);
            break;
          case "error":
            s.setError(evt.payload.message);
            break;
          case "stt.final":
            s.appendUserMessage(evt.payload.text);
            break;
          case "llm.models":
            s.setModelsState({
              endpoint: evt.payload.endpoint,
              models: evt.payload.models,
              error: evt.payload.error ?? null,
              loading: false,
            });
            break;
          case "tts.sentence":
            audio.enqueue(
              evt.payload.audio_b64,
              evt.payload.sample_rate,
              evt.payload.visemes,
            );
            break;
          case "tts.end":
            // Settle the mouth back to neutral when this sentence finishes.
            useStore.getState().setCurrentViseme("rest");
            break;
          case "mcp.tools":
            s.setMcpTools(evt.payload.tools);
            break;
          case "mcp.tool.call": {
            const argsStr = JSON.stringify(evt.payload.args ?? {});
            s.appendToolActivity(`🔧 ${evt.payload.name}(${argsStr})`);
            break;
          }
          case "mcp.tool.result": {
            const { name, ok, result } = evt.payload;
            const trimmed =
              result.length > 240 ? result.slice(0, 240) + "…" : result;
            s.appendToolActivity(`${ok ? "↳" : "⚠"} ${name} → ${trimmed}`);
            break;
          }
          // stt.partial, tts.start, viseme: not used directly yet.
          default:
            break;
        }
      },
      s.setConnected,
    );
    client.start();
    clientRef.current = client;
    return () => {
      client.stop();
      audio.cancel();
    };
  }, []);

  return (
    <div className="app">
      <header>
        <div className="title">Local AI Assistant</div>
        <div className={`badge ${connected ? "ok" : "down"}`}>
          {connected ? "● connected" : "● disconnected"}
        </div>
        <div className="fsm">{fsmState}</div>
        <nav>
          <button
            className={tab === "chat" ? "active" : ""}
            onClick={() => setTab("chat")}
          >
            Chat
          </button>
          <button
            className={tab === "pose" ? "active" : ""}
            onClick={() => setTab("pose")}
          >
            Pose
          </button>
          <button
            className={tab === "settings" ? "active" : ""}
            onClick={() => setTab("settings")}
          >
            Settings
          </button>
        </nav>
      </header>
      <main>
        <Stage state={fsmState} />
        {tab === "chat" ? (
          <Chat
            onSend={(text) => {
              // Sending a message counts as a user gesture — use it to unblock
              // the AudioContext so the eventual TTS audio plays without a wait.
              audioRef.current?.ensureCtx();
              clientRef.current?.send({ type: "chat.input", payload: { text } });
            }}
            onVoiceStart={() => {
              audioRef.current?.ensureCtx();
              clientRef.current?.send({ type: "voice.start", payload: {} });
            }}
            onVoiceAudio={(data, sampleRate) =>
              clientRef.current?.send({
                type: "voice.audio",
                payload: { data, sample_rate: sampleRate },
              })
            }
            onVoiceStop={() =>
              clientRef.current?.send({ type: "voice.stop", payload: {} })
            }
          />
        ) : tab === "pose" ? (
          <PoseEditor
            onSet={(patch) =>
              clientRef.current?.send({ type: "config.set", payload: { patch } })
            }
          />
        ) : (
          <Settings
            onSet={(patch) =>
              clientRef.current?.send({ type: "config.set", payload: { patch } })
            }
            onRefreshModels={() =>
              clientRef.current?.send({ type: "llm.models.list", payload: {} })
            }
          />
        )}
      </main>
    </div>
  );
}
