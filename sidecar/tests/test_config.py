"""Tests for config patch-merge and atomic save/load.

Uses LAA_CONFIG_DIR env var to redirect to a tmpdir so we never touch the
user's real config file.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture()
def fresh_config(tmp_path, monkeypatch):
    monkeypatch.setenv("LAA_CONFIG_DIR", str(tmp_path))
    # Re-import to pick up the new env var.
    if "config" in sys.modules:
        del sys.modules["config"]
    import config  # noqa: WPS433 (test-only import)
    return config


def test_load_creates_default_on_first_run(fresh_config):
    cfg = fresh_config.load()
    assert cfg["llm"]["endpoint"] == "http://127.0.0.1:8080/v1"
    # The config file should now exist on disk.
    assert fresh_config.CONFIG_PATH.exists()


def test_save_is_atomic(fresh_config, tmp_path):
    cfg = fresh_config.load()
    cfg["llm"]["temperature"] = 0.5
    fresh_config.save(cfg)
    on_disk = json.loads(fresh_config.CONFIG_PATH.read_text())
    assert on_disk["llm"]["temperature"] == 0.5
    # No stray tempfiles left behind.
    leftovers = [p for p in tmp_path.iterdir() if p.name.startswith("config.")]
    assert leftovers == [fresh_config.CONFIG_PATH]


def test_patch_deep_merges(fresh_config):
    cfg = fresh_config.load()
    patched = fresh_config.apply_patch(cfg, {"llm": {"temperature": 0.9}})
    assert patched["llm"]["temperature"] == 0.9
    # Other llm fields are preserved.
    assert patched["llm"]["endpoint"] == cfg["llm"]["endpoint"]
    # Sibling sections are preserved.
    assert patched["tts"] == cfg["tts"]


def test_patch_does_not_mutate_input(fresh_config):
    cfg = fresh_config.load()
    before = cfg["llm"]["temperature"]
    _ = fresh_config.apply_patch(cfg, {"llm": {"temperature": 0.9}})
    assert cfg["llm"]["temperature"] == before


def test_load_fills_missing_keys_from_defaults(fresh_config):
    # Write a stripped-down config and verify load() repopulates defaults.
    fresh_config.CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    fresh_config.CONFIG_PATH.write_text(json.dumps({"llm": {"temperature": 0.1}}))
    cfg = fresh_config.load()
    assert cfg["llm"]["temperature"] == 0.1
    assert cfg["llm"]["endpoint"] == "http://127.0.0.1:8080/v1"
    assert "tts" in cfg
