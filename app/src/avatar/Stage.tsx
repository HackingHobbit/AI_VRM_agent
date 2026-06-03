import { lazy, Suspense } from "react";

import type { FsmState } from "../protocol/events";
import { useStore } from "../store/store";
import { ErrorBoundary } from "../ui/ErrorBoundary";
import { PlaceholderStage } from "./PlaceholderStage";

// pixi.js + pixi-live2d-display are heavy and have top-level module side
// effects that can throw before React even mounts. React.lazy() defers
// loading the heavy avatar adapters until they're actually selected.
const Live2DStage = lazy(() =>
  import("./Live2DStage").then((m) => ({ default: m.Live2DStage })),
);
const ThreeStage = lazy(() =>
  import("./ThreeStage").then((m) => ({ default: m.ThreeStage })),
);
const VRMStage = lazy(() =>
  import("./VRMStage").then((m) => ({ default: m.VRMStage })),
);
const GLBStage = lazy(() =>
  import("./GLBStage").then((m) => ({ default: m.GLBStage })),
);

export function Stage({ state }: { state: FsmState }) {
  const config = useStore((s) => s.config);
  const avatar = (config.avatar as Record<string, unknown> | undefined) ?? {};
  const mode = String(avatar.mode ?? "stage");
  const live2dUrl = String(avatar.live2d_model_url ?? "");
  const vrmUrl = String(avatar.vrm_model_url ?? "");
  const glbUrl = String(avatar.glb_model_url ?? "");
  const glbMorphMap = (avatar.glb_morph_map as Record<string, string> | undefined) ?? {};
  const glbRotationY = Number(avatar.glb_rotation_y_deg ?? 0);

  if (mode === "vrm" && vrmUrl) {
    return (
      <ErrorBoundary label="VRM stage">
        <Suspense fallback={<PlaceholderStage state={state} />}>
          <VRMStage modelUrl={vrmUrl} />
        </Suspense>
      </ErrorBoundary>
    );
  }
  if (mode === "glb" && glbUrl) {
    return (
      <ErrorBoundary label="GLB stage">
        <Suspense fallback={<PlaceholderStage state={state} />}>
          <GLBStage
            modelUrl={glbUrl}
            morphMap={glbMorphMap}
            rotationYDeg={glbRotationY}
          />
        </Suspense>
      </ErrorBoundary>
    );
  }
  if (mode === "live2d" && live2dUrl) {
    return (
      <ErrorBoundary label="Live2D stage">
        <Suspense fallback={<PlaceholderStage state={state} />}>
          <Live2DStage modelUrl={live2dUrl} fsmState={state} />
        </Suspense>
      </ErrorBoundary>
    );
  }
  if (mode === "three-cube") {
    return (
      <ErrorBoundary label="Three.js diagnostic">
        <Suspense fallback={<PlaceholderStage state={state} />}>
          <ThreeStage />
        </Suspense>
      </ErrorBoundary>
    );
  }
  return <PlaceholderStage state={state} />;
}
