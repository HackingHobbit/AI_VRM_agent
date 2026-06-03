"""FastAPI + WebSocket entry point for the sidecar.

Tauri spawns this as a subprocess at app launch and kills it on window close.
The Rust host reads stdout for the `LAA_READY <port>` line to know when to
connect the renderer's WS client.

Run standalone for dev:
    uv run --with fastapi --with uvicorn --with httpx --with pydantic \\
        python sidecar/main.py
or via the devloop.sh script.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
from contextlib import asynccontextmanager
from typing import Any

import base64

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from pydantic import TypeAdapter

from pathlib import Path

from client import LlmClient
from config import apply_patch, load as load_config, save as save_config
from kokoro import KokoroTTS
from mcp_client import McpClient
from pipeline import Pipeline
from schema import ClientEvent
from server_launcher import LaunchSpec, launch as launch_llm_server
from state import Fsm
from whisper import WhisperSTT

_CLIENT_EVENT = TypeAdapter(ClientEvent)

# Repo root — sidecar/main.py → sidecar → repo root.
PROJECT_ROOT = Path(__file__).resolve().parent.parent

SERVER_VERSION = "0.5.0-phase6"

log = logging.getLogger("sidecar")


# ─── App state shared across connections ─────────────────────────────────────

class AppState:
    def __init__(self) -> None:
        self.config: dict[str, Any] = load_config()
        self.llm: LlmClient | None = None
        self.llm_server_proc: asyncio.subprocess.Process | None = None
        self.stt: WhisperSTT | None = None
        self.tts: KokoroTTS | None = None
        self.mcp: McpClient | None = None

    async def ensure_llm(self) -> LlmClient:
        if self.llm is None:
            cfg = self.config["llm"]
            self.llm = LlmClient(
                endpoint=cfg["endpoint"],
                model=cfg["model"],
                api_key=cfg.get("api_key", ""),
            )
        return self.llm

    def update_llm(self) -> None:
        """Re-point the cached LlmClient at the current config without
        recreating it (so existing Pipeline references stay valid)."""
        if self.llm is not None:
            cfg = self.config["llm"]
            self.llm.update(
                endpoint=cfg["endpoint"],
                model=cfg["model"],
                api_key=cfg.get("api_key", ""),
            )

    def ensure_stt(self) -> WhisperSTT:
        if self.stt is None:
            self.stt = WhisperSTT(model=self.config["stt"]["model"])
        return self.stt

    def ensure_tts(self) -> KokoroTTS:
        if self.tts is None:
            tts_cfg = self.config.get("tts", {})
            self.tts = KokoroTTS(
                model_path=tts_cfg.get("model", "prince-canuma/Kokoro-82M"),
                voice=tts_cfg.get("voice", "af_heart"),
                speed=float(tts_cfg.get("speed", 1.0)),
            )
        return self.tts

    def reset_tts(self) -> None:
        """Drop the cached KokoroTTS so the next synth picks up new model/voice/speed."""
        self.tts = None

    async def ensure_mcp(self) -> McpClient:
        if self.mcp is None:
            servers = self.config.get("mcp", {}).get("servers", [])
            self.mcp = McpClient(servers, PROJECT_ROOT)
            await self.mcp.start()
        return self.mcp

    def mcp_tools_payload(self) -> dict[str, Any]:
        blocked = self.config.get("mcp", {}).get("blocked_tools", [])
        tools = [t.to_wire() for t in self.mcp.list_tools()] if self.mcp else []
        return {"tools": tools, "blocked": blocked}

    async def maybe_launch_llm_server(self) -> None:
        cfg = self.config["llm"]
        if not cfg.get("auto_launch_server", False):
            return
        port = 8080
        try:
            port = int(cfg["endpoint"].rsplit(":", 1)[-1].split("/")[0])
        except ValueError:
            pass
        self.llm_server_proc = await launch_llm_server(
            LaunchSpec(model=cfg["model"], port=port)
        )

    async def shutdown(self) -> None:
        if self.mcp is not None:
            # Must close in the same task that started it (the lifespan task).
            await self.mcp.aclose()
        if self.llm is not None:
            await self.llm.close()
        if self.llm_server_proc is not None and self.llm_server_proc.returncode is None:
            self.llm_server_proc.terminate()
            try:
                await asyncio.wait_for(self.llm_server_proc.wait(), timeout=5)
            except asyncio.TimeoutError:
                self.llm_server_proc.kill()


state = AppState()


@asynccontextmanager
async def lifespan(_: FastAPI):
    await state.maybe_launch_llm_server()
    # Connect MCP servers from the lifespan task so start()/aclose() share a task.
    try:
        await state.ensure_mcp()
    except Exception as exc:  # noqa: BLE001
        log.warning("MCP startup failed: %s", exc)
    yield
    await state.shutdown()


app = FastAPI(lifespan=lifespan)


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok", "version": SERVER_VERSION}


# ─── WebSocket handler ───────────────────────────────────────────────────────

@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket) -> None:
    await ws.accept()
    log.info("client connected")

    async def emit(event: dict[str, Any]) -> None:
        await ws.send_text(json.dumps(event))

    async def on_state_change(prev: str, curr: str) -> None:
        await emit({"type": "state.changed", "payload": {"state": curr}})

    fsm = Fsm(on_change=on_state_change)
    llm = await state.ensure_llm()
    stt = state.ensure_stt()
    tts = state.ensure_tts()
    pipeline = Pipeline(
        fsm=fsm,
        llm=llm,
        stt=stt,
        tts=tts,
        emit=emit,
        system_prompt=state.config["llm"]["system_prompt"],
        mcp=state.mcp,
        blocked_tools=state.config.get("mcp", {}).get("blocked_tools", []),
    )

    try:
        await emit({
            "type": "hello.ack",
            "payload": {
                "server_version": SERVER_VERSION,
                "capabilities": {
                    "stt": True,
                    "tts": True,
                    "avatar_modes": ["stage", "vrm"],
                    "mcp": bool(state.mcp and state.mcp.has_tools()),
                },
            },
        })
        await emit({
            "type": "config.state",
            "payload": {"config": state.config},
        })
        await emit({"type": "mcp.tools", "payload": state.mcp_tools_payload()})
        await _emit_llm_models(emit, state)

        while True:
            raw = await ws.receive_text()
            try:
                event = _CLIENT_EVENT.validate_python(json.loads(raw))
            except Exception as exc:  # noqa: BLE001
                await emit({
                    "type": "error",
                    "payload": {"code": "bad_event", "message": str(exc)},
                })
                continue
            await _dispatch(event, pipeline, emit)
    except WebSocketDisconnect:
        log.info("client disconnected")
    finally:
        await pipeline.cancel_current()


async def _dispatch(event, pipeline: Pipeline, emit) -> None:  # type: ignore[no-untyped-def]
    t = event.type
    if t == "hello":
        return
    if t == "chat.input":
        await pipeline.chat(event.payload.text)
        return
    if t == "cancel":
        await pipeline.cancel_current()
        return
    if t == "config.get":
        await emit({"type": "config.state", "payload": {"config": state.config}})
        return
    if t == "config.set":
        new_cfg = apply_patch(state.config, event.payload.patch)
        old_llm = state.config.get("llm", {})
        new_llm = new_cfg.get("llm", {})
        llm_changed = any(
            old_llm.get(k) != new_llm.get(k)
            for k in ("endpoint", "api_key", "model")
        )
        endpoint_or_key_changed = (
            old_llm.get("endpoint") != new_llm.get("endpoint")
            or old_llm.get("api_key") != new_llm.get("api_key")
        )
        old_tts = state.config.get("tts", {})
        new_tts = new_cfg.get("tts", {})
        tts_changed = any(
            old_tts.get(k) != new_tts.get(k) for k in ("model", "voice", "speed")
        )
        save_config(new_cfg)
        state.config = new_cfg
        await emit({"type": "config.state", "payload": {"config": state.config}})
        if llm_changed:
            state.update_llm()
        if endpoint_or_key_changed:
            await _emit_llm_models(emit, state)
        if tts_changed:
            state.reset_tts()
            # The Pipeline holds a stale reference; reconnect to pick up the new TTS.
            # Phase 2 polish — for now we just log a hint so the user knows.
            log.info("tts settings changed — reconnect the window to pick them up")
        return
    if t == "llm.models.list":
        await _emit_llm_models(emit, state)
        return
    if t == "voice.start":
        await pipeline.voice_start()
        return
    if t == "voice.audio":
        pcm = base64.b64decode(event.payload.data)
        await pipeline.voice_audio(pcm, event.payload.sample_rate)
        return
    if t == "voice.stop":
        await pipeline.voice_stop()
        return
    if t == "mcp.tools.list":
        await emit({"type": "mcp.tools", "payload": state.mcp_tools_payload()})
        return
    if t == "mcp.tool.approve":
        # Allowlist / auto-run model: tools run automatically unless blocked in
        # config, so there's no per-call approval round-trip. No-op for now.
        return


async def _emit_llm_models(emit, state: AppState) -> None:
    """Query the configured LLM endpoint for available models and ship the
    list to the renderer. Failures are surfaced as a non-empty `error` field
    rather than as an `error` event — the dropdown can show a stale list."""
    endpoint = state.config["llm"]["endpoint"]
    try:
        llm = await state.ensure_llm()
        models = await llm.list_models()
        payload = {"endpoint": endpoint, "models": models, "error": None}
    except Exception as exc:  # noqa: BLE001
        log.warning("list_models failed for %s: %s", endpoint, exc)
        payload = {"endpoint": endpoint, "models": [], "error": str(exc)}
    await emit({"type": "llm.models", "payload": payload})


# ─── Entry point ─────────────────────────────────────────────────────────────

def main() -> None:
    logging.basicConfig(
        level=os.environ.get("LAA_LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    )
    host = os.environ.get("LAA_HOST", "127.0.0.1")
    port = int(os.environ.get("LAA_PORT", "17872"))
    # The Rust host watches stdout for this line.
    print(f"LAA_READY {port}", flush=True)
    uvicorn.run(app, host=host, port=port, log_level="warning")


if __name__ == "__main__":
    sys.exit(main())
