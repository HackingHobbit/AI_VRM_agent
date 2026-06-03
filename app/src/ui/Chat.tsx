import { useEffect, useRef, useState } from "react";

import { useStore } from "../store/store";
import { MicCapture } from "../ws/audio";

type ChatProps = {
  onSend: (text: string) => void;
  onVoiceStart: () => void;
  onVoiceAudio: (b64: string, sampleRate: number) => void;
  onVoiceStop: () => void;
};

export function Chat({ onSend, onVoiceStart, onVoiceAudio, onVoiceStop }: ChatProps) {
  const [input, setInput] = useState("");
  const messages = useStore((s) => s.messages);
  const appendUser = useStore((s) => s.appendUserMessage);
  const lastError = useStore((s) => s.lastError);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length]);

  function send() {
    const trimmed = input.trim();
    if (!trimmed) return;
    appendUser(trimmed);
    onSend(trimmed);
    setInput("");
  }

  return (
    <div className="chat">
      <ol className="messages">
        {messages.map((m, i) => (
          <li key={i} className={`msg ${m.role}`}>
            <span className="role">{m.role}</span>
            <span className="text">{m.text}</span>
          </li>
        ))}
        {lastError ? (
          <li className="msg" style={{ borderColor: "#7a2a2a", color: "#d26a6a" }}>
            <span className="role">error</span>
            <span className="text">{lastError}</span>
          </li>
        ) : null}
        <div ref={bottomRef} />
      </ol>
      <div className="composer">
        <PTTButton
          onStart={onVoiceStart}
          onAudio={onVoiceAudio}
          onStop={onVoiceStop}
        />
        <textarea
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              send();
            }
          }}
          placeholder="Type a message and press Enter, or hold Talk to dictate…"
          rows={2}
        />
        <button onClick={send}>Send</button>
      </div>
    </div>
  );
}

type PTTProps = {
  onStart: () => void;
  onAudio: (b64: string, sampleRate: number) => void;
  onStop: () => void;
};

function PTTButton({ onStart, onAudio, onStop }: PTTProps) {
  const captureRef = useRef<MicCapture | null>(null);
  const [recording, setRecording] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  async function startRec() {
    if (recording) return;
    setErr(null);

    // Early-detect missing browser APIs so the error message is helpful.
    if (typeof navigator === "undefined" || !navigator.mediaDevices?.getUserMedia) {
      setErr("navigator.mediaDevices.getUserMedia not available in this webview");
      onStop();
      return;
    }

    if (!captureRef.current) captureRef.current = new MicCapture();
    setRecording(true);
    onStart();
    try {
      await captureRef.current.start(onAudio);
    } catch (e) {
      console.error("mic capture failed", e);
      const name = e instanceof Error ? e.name : "Error";
      const message = e instanceof Error ? e.message : String(e);
      setErr(`${name}: ${message}`);
      setRecording(false);
      onStop();
    }
  }

  function stopRec() {
    if (!recording) return;
    captureRef.current?.stop();
    setRecording(false);
    onStop();
  }

  // Stop on unmount in case the user navigates away mid-recording.
  useEffect(() => () => captureRef.current?.stop(), []);

  return (
    <div className="ptt-wrap">
      <button
        className={`ptt ${recording ? "active" : ""}`}
        onMouseDown={startRec}
        onMouseUp={stopRec}
        onMouseLeave={recording ? stopRec : undefined}
        onTouchStart={(e) => {
          e.preventDefault();
          startRec();
        }}
        onTouchEnd={(e) => {
          e.preventDefault();
          stopRec();
        }}
        title="Hold to talk"
      >
        {recording ? "● recording" : "🎤 hold to talk"}
      </button>
      {err ? <span className="ptt-err" title={err}>{err}</span> : null}
    </div>
  );
}
