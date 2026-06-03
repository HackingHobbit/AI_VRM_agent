import { useEffect, useRef, useState } from "react";
import { Application, ENV, Graphics, settings, Ticker } from "pixi.js";

// ── Workaround for WKWebView on Apple Silicon ─────────────────────────────
// WKWebView's WebGL reports 0 for MAX_TEXTURE_IMAGE_UNITS, which trips
// PIXI's BatchRenderer shader check ("Invalid value of `0` passed to
// `checkMaxIfStatementsInShader`"). The settings.MAX_TEXTURES override
// doesn't reach the fork's bundled internals, so we monkey-patch
// HTMLCanvasElement.getContext to floor that one query at a safe value.
// The patch is idempotent and only affects the buggy parameter.
function patchWKWebViewGl(): void {
  type Patched = HTMLCanvasElement & { __laaPatched?: boolean };
  const proto = HTMLCanvasElement.prototype as Patched;
  if (proto.__laaPatched) return;
  proto.__laaPatched = true;

  const orig = proto.getContext;
  // The DOM type for getContext is heavily overloaded; we just forward args.
  (proto as unknown as { getContext: (...a: unknown[]) => unknown }).getContext =
    function (this: HTMLCanvasElement, ...args: unknown[]) {
      const ctx = (orig as unknown as (...a: unknown[]) => unknown).apply(this, args);
      const type = args[0];
      if (
        ctx &&
        (type === "webgl" || type === "webgl2" || type === "experimental-webgl")
      ) {
        const gl = ctx as WebGLRenderingContext;
        const realGetParameter = gl.getParameter.bind(gl);
        // WKWebView's WebGL implementation occasionally returns 0 for sizing
        // queries; floor each at the WebGL spec minimum so PIXI / pixi-live2d
        // can size buffers and textures sanely.
        const FLOORS: Record<number, number> = {
          0x8872: 8, // MAX_TEXTURE_IMAGE_UNITS
          0x8b4d: 8, // MAX_COMBINED_TEXTURE_IMAGE_UNITS
          0x8b4c: 8, // MAX_VERTEX_TEXTURE_IMAGE_UNITS
          0x0d33: 2048, // MAX_TEXTURE_SIZE
          0x851c: 2048, // MAX_CUBE_MAP_TEXTURE_SIZE
          0x8b4b: 32, // MAX_VARYING_VECTORS
          0x8869: 16, // MAX_VERTEX_ATTRIBS
          0x8dfb: 256, // MAX_VERTEX_UNIFORM_VECTORS
          0x8dfd: 224, // MAX_FRAGMENT_UNIFORM_VECTORS
        };
        gl.getParameter = ((pname: number) => {
          const v = realGetParameter(pname);
          const floor = FLOORS[pname];
          if (floor !== undefined && (!v || v < floor)) {
            console.warn(
              `[Live2D] gl.getParameter(0x${pname.toString(16)}) reported`,
              v,
              `→ clamping to ${floor}`,
            );
            return floor;
          }
          return v;
        }) as typeof gl.getParameter;
      }
      return ctx;
    };
}

// WebGL 2 in Tauri's WKWebView on Apple Silicon has shader-compilation
// issues that don't surface in WebGL 1 — force the legacy path.
settings.PREFER_ENV = ENV.WEBGL_LEGACY;

// Cubism-4-only sub-entry of the lipsyncpatch fork.
import { Live2DModel } from "pixi-live2d-display-lipsyncpatch/cubism4";

import type { FsmState } from "../protocol/events";
import { useStore } from "../store/store";
import { visemeToMouthParams } from "./visemeMapping";

// Hand pixi-live2d-display the same Ticker the rest of PIXI uses so internal
// motion / parameter updates stay in sync with the canvas redraw loop. Done
// lazily inside the effect (not at module load) so an init failure doesn't
// blank the whole UI before React even mounts.
let _tickerRegistered = false;
function ensureTickerRegistered(): void {
  if (_tickerRegistered) return;
  try {
    Live2DModel.registerTicker(Ticker);
    _tickerRegistered = true;
  } catch (err) {
    console.error("Live2DModel.registerTicker failed:", err);
  }
}

// We smooth mouth-open transitions so abrupt viseme switches don't look like
// jaw-clattering. EXPONENTIAL_SMOOTHING is the fraction of remaining gap to
// close each frame at ~60Hz (≈80 ms time-constant).
const EXPONENTIAL_SMOOTHING = 0.35;
// Blink cadence: open eyes by default; close briefly every BLINK_INTERVAL.
const BLINK_INTERVAL_MS_MIN = 2400;
const BLINK_INTERVAL_MS_MAX = 5500;
const BLINK_DURATION_MS = 120;

interface Props {
  modelUrl: string;
  fsmState: FsmState;
}

export function Live2DStage({ modelUrl, fsmState: _fsmState }: Props) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const appRef = useRef<Application | null>(null);
  const modelRef = useRef<Live2DModel | null>(null);
  // Latest viseme + smoothed mouth state, updated each tick by a Ticker hook.
  const targetParamsRef = useRef<Record<string, number>>({});
  const currentParamsRef = useRef<Record<string, number>>({});
  const blinkRef = useRef<{ nextAt: number; closeUntil: number }>({
    nextAt: 0,
    closeUntil: 0,
  });

  const [loadError, setLoadError] = useState<string | null>(null);
  const [debug, setDebug] = useState<string>("init");
  const viseme = useStore((s) => s.currentViseme);

  // Whenever the viseme changes, update the *target* params. The animation
  // loop interpolates current→target each frame.
  useEffect(() => {
    targetParamsRef.current = visemeToMouthParams(viseme);
  }, [viseme]);

  // Build the PIXI app + load the model. Re-runs only when modelUrl changes.
  useEffect(() => {
    if (!canvasRef.current) return;
    if (typeof (globalThis as { Live2DCubismCore?: unknown }).Live2DCubismCore === "undefined") {
      setLoadError(
        "Live2DCubismCore is missing. The Cubism Core script in index.html didn't load — check the network tab.",
      );
      return;
    }

    setLoadError(null);
    patchWKWebViewGl();
    ensureTickerRegistered();
    const canvas = canvasRef.current;
    const parent = canvas.parentElement;
    if (!parent) {
      // Should never happen after React commits, but guard so a stray
      // re-invocation can't crash the effect.
      setLoadError("canvas has no parent in DOM");
      return;
    }

    // resizeTo can race with React's layout; pass explicit width/height too
    // and re-resize once the parent is measured.
    const initW = Math.max(1, parent.clientWidth || 320);
    const initH = Math.max(1, parent.clientHeight || 480);

    const app = new Application({
      view: canvas,
      width: initW,
      height: initH,
      autoStart: true,
      // Solid background so we can tell whether ANY pixel is being drawn —
      // if Live2D works, we'll switch back to transparent.
      backgroundColor: 0x222a33,
      backgroundAlpha: 1,
      antialias: false,
      resolution: 1,
      autoDensity: false,
    });
    appRef.current = app;
    // Log which renderer type PIXI picked. WebGL → great. CanvasRenderer →
    // means GL context creation failed and we'll need a different approach.
    console.log("[Live2D] PIXI renderer:", app.renderer.type, "gl:", !!(app.renderer as { gl?: unknown }).gl);

    let cancelled = false;
    let tickerHandler: ((delta: number) => void) | null = null;

    // Capture the model's *natural* size once at load and use it as the
    // stable baseline for fit/centering. Reading `model.width` after we've
    // scaled it would compound the resize each tick (0.92×0.92×… → 0).
    let baseW = 0;
    let baseH = 0;
    function recenter() {
      const m = modelRef.current;
      if (!m || baseW === 0 || baseH === 0) return;
      app.renderer.resize(parent!.clientWidth, parent!.clientHeight);
      const fit = Math.min(app.screen.width / baseW, app.screen.height / baseH) * 0.92;
      m.scale.set(fit);
      m.x = (app.screen.width - baseW * fit) / 2;
      m.y = (app.screen.height - baseH * fit) / 2;
      setDebug(
        `base ${baseW.toFixed(0)}x${baseH.toFixed(0)}\n` +
          `screen ${app.screen.width.toFixed(0)}x${app.screen.height.toFixed(0)}\n` +
          `scale ${fit.toFixed(3)} pos ${m.x.toFixed(0)},${m.y.toFixed(0)}`,
      );
    }
    const ro = new ResizeObserver(() => recenter());
    ro.observe(parent);

    // Diagnostic: a 60×60 red square in the top-right tells us whether PIXI
    // is rendering anything at all. Force one explicit render in case
    // autoStart's ticker isn't ticking in this WebView.
    const probe = new Graphics();
    probe.beginFill(0xff3a3a);
    probe.drawRect(0, 0, 60, 60);
    probe.endFill();
    probe.x = initW - 70;
    probe.y = 10;
    app.stage.addChild(probe);
    app.render();

    setDebug(`canvas init ${initW}x${initH}`);

    Live2DModel.from(modelUrl)
      .then((model) => {
        if (cancelled) {
          model.destroy();
          return;
        }
        // Stash the model's natural PIXI-pixel size *before* we scale.
        baseW = model.width;
        baseH = model.height;
        app.stage.addChild(model);
        modelRef.current = model;
        recenter();
        // Kick off an idle motion so the model's mesh actually animates.
        // Without a motion playing some Cubism 4 models render as a blank
        // shape (the parameter values stay at their default zero state).
        try {
          (model as unknown as { motion?: (g: string) => void }).motion?.("Idle");
        } catch (err) {
          console.warn("Live2D idle motion start failed:", err);
        }

        // Initialize a few defaults if the model exposes them.
        const core = (model.internalModel.coreModel as unknown) as {
          setParameterValueById?: (id: string, v: number) => void;
        };
        for (const [id, value] of Object.entries({
          ParamEyeLOpen: 1,
          ParamEyeROpen: 1,
          ParamMouthOpenY: 0,
          ParamMouthForm: 0,
        })) {
          try {
            core.setParameterValueById?.(id, value);
          } catch {
            /* model doesn't expose this parameter; ignore */
          }
        }
        currentParamsRef.current = { ParamMouthOpenY: 0, ParamMouthForm: 0 };
        blinkRef.current = {
          nextAt: performance.now() + randomBetween(BLINK_INTERVAL_MS_MIN, BLINK_INTERVAL_MS_MAX),
          closeUntil: 0,
        };

        // Per-frame: ease params toward target, drive blink, push to model.
        tickerHandler = () => {
          const m = modelRef.current;
          if (!m) return;
          const core2 = (m.internalModel.coreModel as unknown) as {
            setParameterValueById?: (id: string, v: number) => void;
          };

          // Smooth mouth params.
          const target = targetParamsRef.current;
          const current = currentParamsRef.current;
          for (const id of new Set([...Object.keys(target), ...Object.keys(current)])) {
            const t = target[id] ?? 0;
            const c = current[id] ?? 0;
            const next = c + (t - c) * EXPONENTIAL_SMOOTHING;
            current[id] = next;
            try {
              core2.setParameterValueById?.(id, next);
            } catch {
              /* parameter not on this model */
            }
          }

          // Blink.
          const now = performance.now();
          const blink = blinkRef.current;
          if (now >= blink.nextAt && blink.closeUntil === 0) {
            blink.closeUntil = now + BLINK_DURATION_MS;
            blink.nextAt = now + randomBetween(BLINK_INTERVAL_MS_MIN, BLINK_INTERVAL_MS_MAX);
          }
          const eyesOpen = now < blink.closeUntil ? 0 : 1;
          try {
            core2.setParameterValueById?.("ParamEyeLOpen", eyesOpen);
            core2.setParameterValueById?.("ParamEyeROpen", eyesOpen);
          } catch {
            /* no eye params on this model */
          }
          if (now >= blink.closeUntil) blink.closeUntil = 0;
        };
        Ticker.shared.add(tickerHandler);
      })
      .catch((err: unknown) => {
        console.error("failed to load live2d model:", err);
        setLoadError(err instanceof Error ? `${err.name}: ${err.message}` : String(err));
        setDebug("load failed");
      });

    return () => {
      cancelled = true;
      ro.disconnect();
      if (tickerHandler) Ticker.shared.remove(tickerHandler);
      modelRef.current?.destroy();
      modelRef.current = null;
      // `destroy(false, …)` leaves the <canvas> in the DOM so React's
      // StrictMode double-invocation (or any future re-mount) can find the
      // node again. PIXI itself tears down its GL context regardless.
      app.destroy(false, { children: true, texture: true, baseTexture: true });
      appRef.current = null;
    };
  }, [modelUrl]);

  return (
    <div className="live2d-stage">
      <canvas ref={canvasRef} className="live2d-canvas" />
      <div className="live2d-debug">{debug}</div>
      {loadError ? (
        <div className="live2d-error">
          <strong>Live2D failed:</strong>
          <pre>{loadError}</pre>
          <p>
            Check the model URL in Settings, and confirm that{" "}
            <code>window.Live2DCubismCore</code> exists in the JS console.
          </p>
        </div>
      ) : null}
    </div>
  );
}

function randomBetween(min: number, max: number) {
  return min + Math.random() * (max - min);
}
