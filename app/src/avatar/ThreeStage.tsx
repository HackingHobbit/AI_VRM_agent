import { useEffect, useRef, useState } from "react";
import * as THREE from "three";

// Diagnostic-first Three.js stage. Renders a rotating cube on a solid
// background. If THIS doesn't appear, the WebView's WebGL is broken at a
// level Three.js can't paper over either, and we should abandon WebGL
// avatars entirely. If it DOES appear, we layer VRM on top in the next step.

export function ThreeStage() {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [debug, setDebug] = useState("init");

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const parent = canvas.parentElement;
    if (!parent) return;

    const w = Math.max(1, parent.clientWidth || 320);
    const h = Math.max(1, parent.clientHeight || 480);

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({
        canvas,
        antialias: false,
        alpha: false,
        powerPreference: "default",
      });
    } catch (err) {
      const msg = err instanceof Error ? `${err.name}: ${err.message}` : String(err);
      setDebug(`renderer init failed: ${msg}`);
      return;
    }
    renderer.setSize(w, h, false);
    renderer.setClearColor(0x222a33, 1);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(45, w / h, 0.1, 100);
    camera.position.z = 4;

    const cube = new THREE.Mesh(
      new THREE.BoxGeometry(1.5, 1.5, 1.5),
      new THREE.MeshNormalMaterial(),
    );
    scene.add(cube);

    setDebug(
      `three: ${w}x${h}\n` +
        `gl: ${renderer.getContext() ? "ok" : "missing"}\n` +
        `pixel ratio: ${renderer.getPixelRatio()}`,
    );

    let raf = 0;
    function tick() {
      cube.rotation.x += 0.015;
      cube.rotation.y += 0.02;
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
      cancelAnimationFrame(raf);
      ro.disconnect();
      cube.geometry.dispose();
      (cube.material as THREE.Material).dispose();
      renderer.dispose();
    };
  }, []);

  return (
    <div className="live2d-stage">
      <canvas ref={canvasRef} className="live2d-canvas" />
      <div className="live2d-debug">{debug}</div>
    </div>
  );
}
