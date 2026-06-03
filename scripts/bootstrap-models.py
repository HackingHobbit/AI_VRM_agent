#!/usr/bin/env python3
"""Pre-fetch model weights for the configured memory profile.

Phase 0: prints what would be downloaded. Phase 1+ calls into
`huggingface_hub.snapshot_download` for each repo listed.
"""

from __future__ import annotations

import argparse
import sys

PRESETS: dict[str, dict[str, str]] = {
    "tight": {
        "llm": "mlx-community/Qwen2.5-3B-Instruct-4bit",
        "stt": "mlx-community/whisper-tiny-mlx",
    },
    "balanced": {
        "llm": "mlx-community/Qwen2.5-7B-Instruct-4bit",
        "stt": "mlx-community/whisper-small-mlx",
    },
    "standard": {
        "llm": "mlx-community/Qwen2.5-7B-Instruct-4bit",
        "stt": "mlx-community/whisper-medium-mlx",
    },
    "aggressive": {
        "llm": "mlx-community/Qwen2.5-14B-Instruct-4bit",
        "stt": "mlx-community/whisper-medium-mlx",
    },
}


def main() -> int:
    parser = argparse.ArgumentParser(description="Pre-fetch model weights.")
    parser.add_argument("--profile", choices=list(PRESETS), default="balanced")
    args = parser.parse_args()
    print(f"Memory profile: {args.profile}")
    for kind, repo in PRESETS[args.profile].items():
        print(f"  would download {kind:<3} → {repo}")
    print(
        "\nPhase 0 placeholder. Phase 1 wires this to "
        "huggingface_hub.snapshot_download() with progress + resume."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
