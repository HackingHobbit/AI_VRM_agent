# local-ai-assistant

A fully local, virtual AI assistant for Apple Silicon. Configurable LLM
endpoint, voice loop (STT + TTS + lip-sync), and an importable avatar
(Live2D / VRM / talking-head).

This repo is at **Phase 1** of the implementation plan. The voice loop is
wired: hold the **🎤 hold to talk** button, speak, release — the renderer
streams PCM16 to the sidecar over the WS, mlx-whisper transcribes, and the
transcript is fed into the same chat path as typed input. Silero VAD is
available for an upcoming continuous-mode (still PTT-only by default). TTS,
avatar, alignment, MCP, and vector memory remain stubbed behind clean
interfaces for later phases.

## Layout

```
sidecar/         Python — FastAPI + WS server, orchestrator, LLM client, stubs
  schema.py      single source of truth for the WS wire protocol
  config.py      load/save/patch-merge, atomic writes
  pipeline.py    per-connection orchestrator (FSM + LLM + sentence splitter)
  main.py        FastAPI entry point — prints `LAA_READY <port>` to stdout
  whisper.py     STT stub (Phase 1)
  kokoro.py      TTS stub (Phase 2)
  aligner.py     forced-aligner stub (Phase 2)
  liveportrait.py talking-head stub (Phase 5)
  mcp_client.py  MCP tools stub (Phase 6)
  vector.py      sqlite-vec memory stub (Phase 7)
  tests/         pytest — sentences, visemes, config, schema parity (29 tests)

app/             React + Vite renderer
  src/protocol/events.ts   Zod mirror of sidecar/schema.py (parity-tested)
  src/store/store.ts       Zustand app state
  src/ws/client.ts         auto-reconnecting WebSocket client
  src/App.tsx              shell — header, tabs, mounts WsClient
  src/ui/Chat.tsx          chat panel
  src/ui/Settings.tsx      settings panel
  src/avatar/Stage.tsx     placeholder avatar (FSM-coloured circle)

src-tauri/       Tauri 2 host
  src/main.rs    spawns sidecar/main.py, watches stdout for LAA_READY,
                 kills it on window close

scripts/         devloop.sh, bootstrap-models.py
docs/            spec.md, implementation-plan.md (drop yours here)
```

## Prerequisites

- macOS on Apple Silicon. Phase 0 also runs on Linux for dev/CI, but the
  ML phases (1+) expect MLX.
- **Xcode Command Line Tools** — `xcode-select --install`.
- **Rust** (stable) via `rustup` — installs to `~/.cargo`.
- **Tauri CLI 2.x** — `npm install -g @tauri-apps/cli@latest` or `cargo install tauri-cli --version "^2.0"`.
- **Node 20+** and **Python 3.11+**.

## Bring it up

```bash
./scripts/devloop.sh
```

That script will:

1. Create `.venv`, install `sidecar/requirements.txt`.
2. Run `npm install` in `app/`.
3. Run `pytest`.
4. Launch `tauri dev`, which starts the Vite server, builds the Rust host,
   and the host spawns the Python sidecar.

When the window opens you should see:

- The `● connected` badge turn green.
- The FSM badge read `idle`.
- The chat panel ready for input.

Typed chat input streams over WebSocket → orchestrator → configured LLM
endpoint. Phase 0 ships with the endpoint pointing at `http://127.0.0.1:8080/v1`
(the default `mlx_lm.server` address) but auto-launch of the LLM server is
**off** by default. To get a real response, either:

- Install MLX in the venv (`.venv/bin/pip install mlx-lm`), then set
  `llm.auto_launch_server: true` in Settings; or
- Point `llm.endpoint` at any OpenAI-compatible server you already have running
  (Ollama via `/v1`, LM Studio, vLLM, etc.).

Until then, sending a chat message will trigger an `llm_failed` event, but the
FSM transitions and protocol round-trip are observable in the UI.

## Manual sanity check (no Tauri build)

```bash
# Terminal 1 — start the sidecar directly.
.venv/bin/python sidecar/main.py
# It will print `LAA_READY 17872` then run uvicorn on port 17872.

# Terminal 2 — start the renderer in a browser.
cd app && npm run dev
# Open http://localhost:5173 — the WS will connect to ws://127.0.0.1:17872/ws.
```

## Phase 1 acceptance

- [x] Repo scaffolded with directory layout above.
- [x] WS protocol defined in Pydantic (`sidecar/schema.py`) and mirrored
      in Zod (`app/src/protocol/events.ts`); `voice.*` events plumbed end-to-end.
- [x] Pytest suite (44 tests) green: sentences, visemes, config, schema
      parity, resample, VAD hysteresis.
- [x] Sidecar advertises `stt: true` in `hello.ack` capabilities.
- [ ] Hold-to-talk records, mlx-whisper transcribes, `stt.final` lands in
      the chat panel as a user message, and the LLM path runs (assuming an
      endpoint is configured).

The last box is checked on your Mac on first run — mlx-whisper will
download the model (~280 MB for `whisper-small-mlx`) the first time you
release the PTT button. Subsequent calls reuse the cached weights.

## What's next

See `docs/implementation-plan.md` for the phase ladder. Phase 2 is TTS +
forced alignment (Kokoro via mlx-audio + CTC aligner producing visemes).
Phase 3 is Live2D (first demo-able avatar milestone). Phases 4-5 add VRM
and the talking head; Phases 6-7 add MCP tools and long-term memory.
