#!/usr/bin/env bash
# Dev bring-up.
#
# On macOS, `tauri dev` runs the binary loosely (not as a .app bundle), so
# WKWebView refuses to expose navigator.mediaDevices.getUserMedia — there's
# no Info.plist with NSMicrophoneUsageDescription for it to read.
#
# This script builds the binary with cargo (matching what `tauri dev` does
# under the hood) and then wraps it in a minimal .app bundle structure so
# Info.plist + entitlements + TCC mic permission all line up.

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

# shellcheck disable=SC1091
[ -f "$HOME/.cargo/env" ] && source "$HOME/.cargo/env"

if [ ! -d .venv ]; then
  echo ">> creating Python venv at .venv"
  python3 -m venv .venv
fi

echo ">> syncing sidecar deps"
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r sidecar/requirements.txt

if [ ! -d app/node_modules ]; then
  echo ">> installing app deps"
  (cd app && npm install)
fi

echo ">> running tests"
.venv/bin/pytest sidecar/tests/ -q

echo ">> building Rust host (dev mode)"
(cd src-tauri && cargo build)

# Wrap the dev binary in an .app bundle so WKWebView trusts mic access.
APP="src-tauri/target/debug/local-ai-assistant.app"
echo ">> wrapping dev binary as $APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp src-tauri/Info.plist "$APP/Contents/Info.plist"
cp -f src-tauri/icons/icon.png "$APP/Contents/Resources/icon.png"
# Copy (not symlink) — macOS Launch Services rejects symlinked main executables.
cp -f "src-tauri/target/debug/local-ai-assistant" "$APP/Contents/MacOS/local-ai-assistant"

# Reuse an already-running Vite on :5173 if one is alive; otherwise start one.
if curl -fs -o /dev/null http://localhost:5173/; then
  echo ">> reusing existing Vite dev server on :5173"
  VITE_PID=""
else
  # Make sure nothing stale is squatting on the port.
  PIDS_ON_5173=$(lsof -ti tcp:5173 || true)
  if [ -n "$PIDS_ON_5173" ]; then
    echo ">> killing stale process(es) on :5173 ($PIDS_ON_5173)"
    kill $PIDS_ON_5173 || true
    sleep 0.5
  fi
  echo ">> starting Vite dev server"
  (cd app && npm run dev) &
  VITE_PID=$!

  echo ">> waiting for Vite to be ready on :5173"
  for _ in $(seq 1 40); do
    if curl -fs -o /dev/null http://localhost:5173/; then break; fi
    sleep 0.5
  done
fi
trap '[ -n "${VITE_PID:-}" ] && kill "$VITE_PID" 2>/dev/null; true' EXIT INT TERM

echo ">> launching app bundle (close the window to exit)"
# -W: block until the app exits. -F: fresh start (don't reuse existing instance).
open -W -F "$APP"
