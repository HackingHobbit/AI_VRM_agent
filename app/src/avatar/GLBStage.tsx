import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";

import { useStore } from "../store/store";
import { visemeToVrmWeights, MOUTH_PRESETS, type VrmMouthWeights } from "./vrmVisemeMapping";

// Loads any GLB and displays it. No VRM plugin → no Humanoid spec → we can't
// auto-find the head bone. Instead we frame the scene's bounding box and look
// at the upper third (where a head would be on a typical full-body model).
//
// Lip-sync is driven by per-mesh morph targets. If the model has VRM-named
// morphs (`aa`, `ih`, …), they're picked up automatically. Otherwise the
// user maps each viseme to whichever name the model uses, in Settings.

const SMOOTHING = 0.4;
const BLINK_MIN_MS = 2400;
const BLINK_MAX_MS = 5500;
const BLINK_DURATION_MS = 140;

type MorphMap = {
  aa?: string;
  ih?: string;
  ou?: string;
  ee?: string;
  oh?: string;
  blink?: string;
};

interface Props {
  modelUrl: string;
  morphMap: MorphMap;
  rotationYDeg: number;
}

interface MorphTarget {
  mesh: THREE.Mesh;
  idx: number;
}

export function GLBStage({ modelUrl, morphMap, rotationYDeg }: Props) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const sceneRootRef = useRef<THREE.Object3D | null>(null);
  // Map of morph-target-name → list of (mesh, influence index) — a single
  // logical morph can appear on multiple meshes (face + teeth + tongue).
  const morphIndexRef = useRef<Map<string, MorphTarget[]>>(new Map());
  // Latest target + smoothed current viseme weights, keyed by morph name.
  const targetWeightsRef = useRef<Record<string, number>>({});
  const currentWeightsRef = useRef<Record<string, number>>({});
  const [debug, setDebug] = useState("init");
  const [loadError, setLoadError] = useState<string | null>(null);

  const viseme = useStore((s) => s.currentViseme);

  // Translate the viseme into morph weights by name, given the user's map.
  useEffect(() => {
    const vrmWeights: VrmMouthWeights = visemeToVrmWeights(viseme);
    const next: Record<string, number> = {};
    // Zero out anything we've previously touched so a stale mouth shape can't
    // linger.
    for (const morphName of Object.keys(targetWeightsRef.current)) {
      next[morphName] = 0;
    }
    for (const preset of MOUTH_PRESETS) {
      const morphName = (morphMap[preset]?.trim() || preset);
      next[morphName] = vrmWeights[preset];
    }
    targetWeightsRef.current = next;
  }, [viseme, morphMap]);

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
    scene.add(new THREE.AmbientLight(0xffffff, 0.6));
    const key = new THREE.DirectionalLight(0xffffff, 0.9);
    key.position.set(0.5, 1.5, 1.0);
    scene.add(key);

    const camera = new THREE.PerspectiveCamera(30, w / h, 0.05, 100);
    camera.position.set(0, 1.4, 2);
    camera.lookAt(0, 1.4, 0);

    const loader = new GLTFLoader();
    let cancelled = false;
    let raf = 0;
    let nextBlinkAt = performance.now() + randRange(BLINK_MIN_MS, BLINK_MAX_MS);
    let blinkCloseUntil = 0;

    setDebug(`init ${w}x${h}\nloading ${shortUrl(modelUrl)}…`);

    loader
      .loadAsync(modelUrl)
      .then((gltf) => {
        if (cancelled) return;
        const root = gltf.scene;
        root.rotation.y = (rotationYDeg * Math.PI) / 180;
        scene.add(root);
        sceneRootRef.current = root;

        // Discover all morph targets across the loaded meshes.
        const index = new Map<string, MorphTarget[]>();
        const morphNames = new Set<string>();
        root.traverse((obj) => {
          if (!(obj instanceof THREE.Mesh)) return;
          const mesh = obj as THREE.Mesh;
          const dict = mesh.morphTargetDictionary;
          if (!dict || !mesh.morphTargetInfluences) return;
          for (const [name, idx] of Object.entries(dict)) {
            morphNames.add(name);
            const list = index.get(name) ?? [];
            list.push({ mesh, idx });
            index.set(name, list);
          }
        });
        morphIndexRef.current = index;

        // Frame the model by its bounding box. Aim at the upper third so a
        // typical full-body avatar shows head + chest. For a head-only model
        // this just centers on the visible geometry.
        const box = new THREE.Box3().setFromObject(root);
        const size = new THREE.Vector3();
        const center = new THREE.Vector3();
        box.getSize(size);
        box.getCenter(center);

        const targetY = center.y + size.y * 0.3;
        const dist = Math.max(size.y, size.x) * 1.2 + 0.3;
        camera.position.set(center.x, targetY, center.z + dist);
        camera.lookAt(center.x, targetY, center.z);
        camera.near = Math.max(0.01, dist / 100);
        camera.far = dist * 50;
        camera.updateProjectionMatrix();

        // Surface the discovered morphs to the user so they know what to put
        // in the per-viseme map in Settings.
        const sortedNames = [...morphNames].sort();
        setDebug(
          `loaded GLB\nsize ${size.x.toFixed(2)}×${size.y.toFixed(2)}×${size.z.toFixed(2)}\n` +
            `${sortedNames.length} morph target(s):\n` +
            (sortedNames.length > 0
              ? sortedNames.slice(0, 12).join("\n") +
                (sortedNames.length > 12 ? `\n…+${sortedNames.length - 12} more` : "")
              : "(none — lip-sync will be silent)"),
        );
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        console.error("GLB load failed:", err);
        const msg = err instanceof Error ? `${err.name}: ${err.message}` : String(err);
        setLoadError(msg);
        setDebug("load failed");
      });

    function tick() {
      if (cancelled) return;
      const morphs = morphIndexRef.current;
      if (morphs.size > 0) {
        const target = targetWeightsRef.current;
        const current = currentWeightsRef.current;
        for (const name of new Set([...Object.keys(target), ...Object.keys(current)])) {
          const t = target[name] ?? 0;
          const c = current[name] ?? 0;
          const next = c + (t - c) * SMOOTHING;
          current[name] = next;
          const list = morphs.get(name);
          if (!list) continue;
          for (const { mesh, idx } of list) {
            mesh.morphTargetInfluences![idx] = next;
          }
        }

        // Blink loop on the configured (or default) blink morph.
        const blinkName = morphMap.blink?.trim() || "blink";
        const blinkList = morphs.get(blinkName);
        if (blinkList) {
          const now = performance.now();
          if (now >= nextBlinkAt && blinkCloseUntil === 0) {
            blinkCloseUntil = now + BLINK_DURATION_MS;
            nextBlinkAt = now + randRange(BLINK_MIN_MS, BLINK_MAX_MS);
          }
          const blinkValue = now < blinkCloseUntil ? 1 : 0;
          for (const { mesh, idx } of blinkList) {
            mesh.morphTargetInfluences![idx] = blinkValue;
          }
          if (now >= blinkCloseUntil) blinkCloseUntil = 0;
        }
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
      sceneRootRef.current?.traverse((obj) => {
        if (obj instanceof THREE.Mesh) {
          obj.geometry?.dispose();
          const mat = obj.material;
          if (Array.isArray(mat)) mat.forEach((m) => m.dispose());
          else (mat as THREE.Material | undefined)?.dispose();
        }
      });
      sceneRootRef.current = null;
      morphIndexRef.current.clear();
      renderer.dispose();
    };
  }, [modelUrl, morphMap.blink, rotationYDeg]);

  return (
    <div className="live2d-stage">
      <canvas ref={canvasRef} className="live2d-canvas" />
      <div className="live2d-debug">{debug}</div>
      {loadError ? (
        <div className="live2d-error">
          <strong>GLB failed:</strong>
          <pre>{loadError}</pre>
          <p>Check the model URL in Settings. The file must be a <code>.glb</code> (binary glTF).</p>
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
