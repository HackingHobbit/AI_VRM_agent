"""Config load/save with atomic writes and patch-merge.

The config file lives at `~/.config/local-ai-assistant/config.json`. We never
overwrite it in place — writes go to a sibling tempfile and are then renamed,
so a crash mid-write can't corrupt the file. `apply_patch` does a deep merge
so the renderer can send partial updates over the wire.
"""

from __future__ import annotations

import json
import os
import tempfile
from copy import deepcopy
from pathlib import Path
from typing import Any

CONFIG_DIR = Path(os.environ.get("LAA_CONFIG_DIR", Path.home() / ".config" / "local-ai-assistant"))
CONFIG_PATH = CONFIG_DIR / "config.json"

# Phase 0 default config. Phases 1+ add to this.
DEFAULT_CONFIG: dict[str, Any] = {
    "llm": {
        "endpoint": "http://127.0.0.1:8080/v1",
        "model": "mlx-community/Qwen2.5-7B-Instruct-4bit",
        "api_key": "",
        "max_tokens": 1024,
        "temperature": 0.7,
        "system_prompt": "You are a helpful local AI assistant.",
        # Off by default for Phase 0 — flip on once mlx_lm is installed (Phase 1).
        "auto_launch_server": False,
    },
    "stt": {
        "model": "mlx-community/whisper-small-mlx",
        "language": "en",
    },
    "tts": {
        "model": "prince-canuma/Kokoro-82M",
        "voice": "af_heart",
        "speed": 1.0,
        "sample_rate": 24000,
    },
    "avatar": {
        "mode": "vrm",  # vrm | stage (placeholder)
        # VRM resting pose. See `app/src/avatar/vrmPoses.ts` for the built-in
        # pose registry — choose one that suits the model. The AI can later
        # switch poses via the chat path (planned).
        "pose": "arms_down",
        # User-authored poses created in the Settings pose editor. Each entry:
        #   {"id": str, "label": str, "rotations": {<bone>: [x, y, z]}}
        # where rotations are local-space Euler angles in radians (XYZ order).
        # Selectable by `pose` (above) just like the built-ins.
        "custom_poses": [],
        # URL or path served by Vite. Drop local model files into
        # app/public/models/<name>/ and reference them as /models/<name>/...
        "live2d_model_url": "",
        "vrm_model_url": "",
        "glb_model_url": "",
        # Y-axis rotation in degrees applied to a raw GLB on load. Many GLBs
        # are authored facing -Z and render with their back to a +Z camera;
        # set this to 180 to turn them around.
        "glb_rotation_y_deg": 0.0,
        # Morph-target name mapping for raw GLBs. Blank values fall back to
        # the viseme name itself, so VRM-conformant GLBs work as-is.
        "glb_morph_map": {
            "aa": "",
            "ih": "",
            "ou": "",
            "ee": "",
            "oh": "",
            "blink": "",
        },
        "liveportrait_image": "",
    },
    "mcp": {
        # Each server is spawned over stdio. `command` may be "${PYTHON}" to
        # use the sidecar's own interpreter; repo-relative `args` paths are
        # resolved to absolute at launch. Set `enabled: false` to skip one.
        "servers": [
            {
                "name": "demo",
                "command": "${PYTHON}",
                "args": ["sidecar/mcp_servers/demo.py"],
                "env": {},
                "enabled": True,
            },
            {
                "name": "web",
                "command": "${PYTHON}",
                "args": ["sidecar/mcp_servers/websearch.py"],
                "env": {"SEARXNG_URL": "http://localhost:8080"},
                "enabled": True,
            },
            {
                "name": "files",
                "command": "${PYTHON}",
                "args": ["sidecar/mcp_servers/files.py"],
                # Sandbox root for all file ops. Point this at a real project
                # dir if you want, but writes/deletes there auto-run.
                "env": {"FILES_ROOT": "~/ai-assistant-files"},
                "enabled": True,
            },
        ],
        # Allowlist / auto-run model: every discovered tool runs automatically
        # unless its exposed name (e.g. "demo__echo") is listed here.
        "blocked_tools": [],
    },
    "memory_profile": "balanced",  # tight | balanced | standard | aggressive
    "ui": {
        "theme": "dark",
        "always_on_top": False,
    },
}


def load() -> dict[str, Any]:
    """Load config, creating defaults on first run. Missing keys are filled in
    from `DEFAULT_CONFIG` so old config files keep working after upgrades.
    """
    if not CONFIG_PATH.exists():
        save(DEFAULT_CONFIG)
        return deepcopy(DEFAULT_CONFIG)
    with CONFIG_PATH.open("r", encoding="utf-8") as fh:
        cfg = json.load(fh)
    merged = deepcopy(DEFAULT_CONFIG)
    _deep_merge(merged, cfg)
    return merged


def save(cfg: dict[str, Any]) -> None:
    """Atomic save: write to a tempfile in the same dir, then rename."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix="config.", suffix=".tmp", dir=CONFIG_DIR)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(cfg, fh, indent=2, sort_keys=True)
            fh.write("\n")
        os.replace(tmp_path, CONFIG_PATH)
    except Exception:
        try:
            os.unlink(tmp_path)
        except FileNotFoundError:
            pass
        raise


def apply_patch(cfg: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    """Return a new config with `patch` deep-merged onto `cfg` (immutable)."""
    out = deepcopy(cfg)
    _deep_merge(out, patch)
    return out


def _deep_merge(dst: dict[str, Any], src: dict[str, Any]) -> None:
    for key, value in src.items():
        if (
            key in dst
            and isinstance(dst[key], dict)
            and isinstance(value, dict)
        ):
            _deep_merge(dst[key], value)
        else:
            dst[key] = deepcopy(value)
