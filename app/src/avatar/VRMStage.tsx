import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { VRMLoaderPlugin, VRMUtils, type VRM } from "@pixiv/three-vrm";

import { useStore } from "../store/store";
import { MOUTH_PRESETS, visemeToVrmWeights } from "./vrmVisemeMapping";
import {
  ALL_POSED_BONES,
  resolvePoseRotations,
  type CustomPose,
  type PoseRotations,
} from "./vrmPoses";

// Three.js + three-vrm avatar stage. Loads a .vrm model from the URL set in
// config.avatar.vrm_model_url, drives mouth shapes from the viseme stream,
// and runs an idle blink + subtle breathing loop. Falls back to a clear
// error message if the file can't be loaded.

const SMOOTHING = 0.4; // mouth weight EMA per frame
const BLINK_MIN_MS = 2400;
const BLINK_MAX_MS = 5500;
const BLINK_DURATION_MS = 140;

interface Props {
  modelUrl: string;
}

// Camera dolly limits, as a multiple of the framed-on-load distance.
const ZOOM_MIN = 0.25;
const ZOOM_MAX = 4.0;
const ZOOM_STEP = 1.15; // per button click / wheel notch

// Stable empty array so the Zustand selector never returns a fresh reference
// (which would retrigger useSyncExternalStore on every render → infinite loop).
const NO_CUSTOM_POSES: CustomPose[] = [];

export function VRMStage({ modelUrl }: Props) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const vrmRef = useRef<VRM | null>(null);
  const currentWeightsRef = useRef<Record<string, number>>({});
  // Imperative dolly handle, populated once the render loop is set up. The
  // overlay buttons call through this ref so they don't re-bind the effect.
  const dollyRef = useRef<((factor: number) => void) | null>(null);
  const [debug, setDebug] = useState("init");
  const [loadError, setLoadError] = useState<string | null>(null);
  const viseme = useStore((s) => s.currentViseme);
  const poseId = useStore((s) => {
    const avatar = (s.config.avatar as Record<string, unknown> | undefined) ?? {};
    return String(avatar.pose ?? "arms_down");
  });
  // Select the raw stored reference (array or undefined — both stable across
  // renders), then fall back to a shared constant. Returning `?? []` *inside*
  // the selector would mint a new array each call and loop forever.
  const customPoses =
    useStore((s) => {
      const avatar = s.config.avatar as Record<string, unknown> | undefined;
      return avatar?.custom_poses as CustomPose[] | undefined;
    }) ?? NO_CUSTOM_POSES;
  // Live editor override — when set, takes precedence over the named pose.
  const liveRotations = useStore((s) => s.liveRotations);

  // Update target weights on every viseme change; the animation loop reads
  // them through a ref so we don't have to re-bind the render loop.
  const targetWeightsRef = useRef<Record<string, number>>({});
  useEffect(() => {
    targetWeightsRef.current = visemeToVrmWeights(viseme);
  }, [viseme]);

  // The rotation map currently in effect: the live editor override if present,
  // otherwise the resolved named/custom pose. Re-applied whenever any of those
  // change. The model-load effect also applies it once on first mount.
  const activeRotations: PoseRotations =
    liveRotations ?? resolvePoseRotations(poseId, customPoses);
  const activeRotationsRef = useRef(activeRotations);
  useEffect(() => {
    activeRotationsRef.current = activeRotations;
    const vrm = vrmRef.current;
    if (vrm) applyRotations(vrm, activeRotations);
    // activeRotations is recomputed each render; depend on its inputs instead.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [liveRotations, poseId, customPoses]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const parent = canvas.parentElement;
    if (!parent) {
      setLoadError("canvas has no parent in DOM");
      return;
    }

    const w = Math.max(1, parent.clientWidth || 320);
    const h = Math.max(1, parent.clientHeight || 480);

    const renderer = new THREE.WebGLRenderer({
      canvas,
      antialias: true,
      alpha: false,
    });
    renderer.setSize(w, h, false);
    renderer.setClearColor(0x1a1f25, 1);
    renderer.outputColorSpace = THREE.SRGBColorSpace;

    const scene = new THREE.Scene();

    // Decent default lighting — ambient + a key light from above-front so
    // the face isn't a black silhouette.
    scene.add(new THREE.AmbientLight(0xffffff, 0.6));
    const key = new THREE.DirectionalLight(0xffffff, 0.9);
    key.position.set(0.5, 1.5, 1.0);
    scene.add(key);

    // Default camera framing head + upper torso. VRMs are anchored at the
    // feet, so y ≈ 1.4 m is roughly head height. We re-aim once the model
    // loads and we can read the actual head bone.
    const camera = new THREE.PerspectiveCamera(28, w / h, 0.1, 100);
    camera.position.set(0, 1.35, 2.0);
    camera.lookAt(0, 1.2, 0);

    // Orbit-camera state. The camera always looks at `pivot` and sits on a
    // horizontal ring of radius `dist` around it at angle `yaw`. Two behaviors
    // ride on this:
    //   • Zoom (wheel / buttons) changes `dist`.
    //   • Drag left/right changes `yaw`, pivoting the avatar.
    // As we zoom out, `pivot.y` slides from head height down toward the body
    // center so the frame fills with the figure instead of empty space above
    // the head.
    const pivot = new THREE.Vector3(0, 1.2, 0); // x/z fixed on load; y from zoom
    let headPivotY = 1.2; // pivot.y when zoomed all the way in
    let bodyPivotY = 0.9; // pivot.y when zoomed all the way out
    let baseDistance = 1.5; // distance at zoom factor 1.0
    let dist = baseDistance;
    let yaw = 0; // 0 = front view (camera on +Z)
    const EYE_Y = 0.06; // camera sits slightly above pivot → gentle down-tilt

    const updateCamera = () => {
      const zoomFactor = dist / baseDistance;
      // t: 0 at zoom factor ≤ 1, ramping to 1 at full zoom-out.
      const t = THREE.MathUtils.clamp((zoomFactor - 1) / (ZOOM_MAX - 1), 0, 1);
      pivot.y = THREE.MathUtils.lerp(headPivotY, bodyPivotY, t);
      camera.position.set(
        pivot.x + Math.sin(yaw) * dist,
        pivot.y + EYE_Y,
        pivot.z + Math.cos(yaw) * dist,
      );
      camera.lookAt(pivot);
    };

    const dolly = (factor: number) => {
      dist = THREE.MathUtils.clamp(
        dist * factor,
        baseDistance * ZOOM_MIN,
        baseDistance * ZOOM_MAX,
      );
      updateCamera();
    };
    dollyRef.current = dolly;

    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      // Wheel up (deltaY < 0) zooms in → factor < 1.
      dolly(e.deltaY < 0 ? 1 / ZOOM_STEP : ZOOM_STEP);
    };
    canvas.addEventListener("wheel", onWheel, { passive: false });

    // Drag left/right to orbit the camera around the avatar's vertical axis.
    const DRAG_SENS = 0.01; // radians of yaw per pixel dragged
    let dragging = false;
    let lastX = 0;
    const onPointerDown = (e: PointerEvent) => {
      dragging = true;
      lastX = e.clientX;
      canvas.setPointerCapture?.(e.pointerId);
    };
    const onPointerMove = (e: PointerEvent) => {
      if (!dragging) return;
      const dx = e.clientX - lastX;
      lastX = e.clientX;
      yaw += dx * DRAG_SENS;
      updateCamera();
    };
    const onPointerUp = (e: PointerEvent) => {
      dragging = false;
      canvas.releasePointerCapture?.(e.pointerId);
    };
    canvas.addEventListener("pointerdown", onPointerDown);
    canvas.addEventListener("pointermove", onPointerMove);
    canvas.addEventListener("pointerup", onPointerUp);
    canvas.addEventListener("pointercancel", onPointerUp);

    // Loader stack: GLTF + the VRM plugin so `gltf.userData.vrm` is populated.
    const loader = new GLTFLoader();
    loader.register((parser) => new VRMLoaderPlugin(parser));

    let cancelled = false;
    let raf = 0;
    const clock = new THREE.Clock();
    let nextBlinkAt = performance.now() + randRange(BLINK_MIN_MS, BLINK_MAX_MS);
    let blinkCloseUntil = 0;

    setDebug(`init ${w}x${h}\nloading ${shortUrl(modelUrl)}…`);

    loader
      .loadAsync(modelUrl)
      .then((gltf) => {
        if (cancelled) return;
        const vrm = gltf.userData.vrm as VRM | undefined;
        if (!vrm) {
          setLoadError("loaded GLTF but no VRM userData — is this a .vrm file?");
          return;
        }
        // VRMUtils.removeUnnecessaryVertices is recommended by three-vrm for
        // performance. Wrap in try since some VRM 0.x models lack required data.
        try {
          VRMUtils.removeUnnecessaryVertices(gltf.scene);
        } catch {
          /* not all models need this; ignore */
        }
        // VRM 0.x models are authored facing -Z; VRM 1.0 faces +Z. We rotate
        // 0.x models to match three.js's "camera at +Z looks at origin" so the
        // avatar always faces us out of the box.
        if (vrm.meta?.metaVersion === "0") {
          VRMUtils.rotateVRM0(vrm);
        }
        applyRotations(vrm, activeRotationsRef.current);
        scene.add(vrm.scene);
        vrmRef.current = vrm;

        // Frame the avatar. The zoomed-in pivot sits just below the head bone
        // (so face + shoulders fill the view); the zoomed-out pivot sits at the
        // model's vertical center (≈ hips) so the whole figure is framed when
        // you pull back.
        const head = vrm.humanoid?.getNormalizedBoneNode("head");
        const box = new THREE.Box3().setFromObject(vrm.scene);
        const center = new THREE.Vector3();
        box.getCenter(center);
        if (head) {
          const headPos = new THREE.Vector3();
          head.getWorldPosition(headPos);
          pivot.x = headPos.x;
          pivot.z = headPos.z;
          headPivotY = headPos.y - 0.15;
          bodyPivotY = Math.min(center.y, headPivotY - 0.2);
          baseDistance = 1.5;
          dist = baseDistance;
        }
        updateCamera();
        setDebug(
          `loaded VRM\nhead@${head ? "ok" : "missing"}\ndrag = rotate · scroll = zoom`,
        );
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        console.error("VRM load failed:", err);
        const msg = err instanceof Error ? `${err.name}: ${err.message}` : String(err);
        setLoadError(msg);
        setDebug("load failed");
      });

    function tick() {
      if (cancelled) return;
      const delta = clock.getDelta();
      const vrm = vrmRef.current;
      if (vrm) {
        // Mouth — ease current → target each frame.
        const target = targetWeightsRef.current;
        const current = currentWeightsRef.current;
        for (const preset of MOUTH_PRESETS) {
          const t = target[preset] ?? 0;
          const c = current[preset] ?? 0;
          const next = c + (t - c) * SMOOTHING;
          current[preset] = next;
          vrm.expressionManager?.setValue(preset, next);
        }

        // Blink loop.
        const now = performance.now();
        if (now >= nextBlinkAt && blinkCloseUntil === 0) {
          blinkCloseUntil = now + BLINK_DURATION_MS;
          nextBlinkAt = now + randRange(BLINK_MIN_MS, BLINK_MAX_MS);
        }
        const blinkValue = now < blinkCloseUntil ? 1 : 0;
        vrm.expressionManager?.setValue("blink", blinkValue);
        if (now >= blinkCloseUntil) blinkCloseUntil = 0;

        vrm.update(delta);
      }
      renderer.render(scene, camera);
      raf = requestAnimationFrame(tick);
    }
    tick();

    const ro = new ResizeObserver(() => {
      const nw = Math.max(1, parent.clientWidth);
      const nh = Math.max(1, parent.clientHeight);
      renderer.setSize(nw, nh, false);
      camera.aspect = nw / nh;
      camera.updateProjectionMatrix();
    });
    ro.observe(parent);

    return () => {
      cancelled = true;
      cancelAnimationFrame(raf);
      ro.disconnect();
      canvas.removeEventListener("wheel", onWheel);
      canvas.removeEventListener("pointerdown", onPointerDown);
      canvas.removeEventListener("pointermove", onPointerMove);
      canvas.removeEventListener("pointerup", onPointerUp);
      canvas.removeEventListener("pointercancel", onPointerUp);
      dollyRef.current = null;
      const vrm = vrmRef.current;
      if (vrm) {
        VRMUtils.deepDispose(vrm.scene);
      }
      vrmRef.current = null;
      renderer.dispose();
    };
  }, [modelUrl]);

  return (
    <div className="live2d-stage">
      <canvas ref={canvasRef} className="live2d-canvas" />
      <div className="live2d-debug">{debug}</div>
      <div className="zoom-controls">
        <button
          type="button"
          title="Zoom in"
          onClick={() => dollyRef.current?.(1 / ZOOM_STEP)}
        >
          +
        </button>
        <button
          type="button"
          title="Zoom out"
          onClick={() => dollyRef.current?.(ZOOM_STEP)}
        >
          −
        </button>
      </div>
      {loadError ? (
        <div className="live2d-error">
          <strong>VRM failed:</strong>
          <pre>{loadError}</pre>
          <p>
            Check the model URL in Settings. The file must be a <code>.vrm</code>
            {" "}(VRM 0.x or 1.x). Models from{" "}
            <code>https://hub.vroid.com</code> with a permissive license work.
          </p>
        </div>
      ) : null}
    </div>
  );
}

function randRange(min: number, max: number) {
  return min + Math.random() * (max - min);
}

function shortUrl(u: string) {
  return u.length > 40 ? "…" + u.slice(-37) : u;
}

// Apply a raw bone-rotation map. Every editable/posed bone is reset to
// identity first, so switching from "thinking" → "arms_down" (or dragging a
// slider back to 0) never leaves a stale joint bent.
function applyRotations(vrm: VRM, rotations: PoseRotations): void {
  const humanoid = vrm.humanoid;
  if (!humanoid) return;
  for (const bone of ALL_POSED_BONES) {
    const node = humanoid.getNormalizedBoneNode(bone);
    if (!node) continue;
    const rot = rotations[bone];
    if (rot) node.rotation.set(rot[0], rot[1], rot[2]);
    else node.rotation.set(0, 0, 0);
  }
}
