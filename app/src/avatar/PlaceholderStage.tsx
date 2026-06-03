import type { FsmState } from "../protocol/events";
import { useStore } from "../store/store";

// Phase 0/2 placeholder. The colored circle reflects the FSM state and shows
// the current viseme letter while the avatar is "speaking". Phase 3+ swaps
// this for the Live2D adapter (and later VRM / LivePortrait).

const COLOR: Record<FsmState, string> = {
  idle: "#3a4452",
  listening: "#3aa78a",
  thinking: "#f0a23a",
  speaking: "#3a8aff",
};

export function PlaceholderStage({ state }: { state: FsmState }) {
  const viseme = useStore((s) => s.currentViseme);
  const showViseme = state === "speaking" && viseme && viseme !== "rest";
  return (
    <div className="stage">
      <div className="avatar" style={{ backgroundColor: COLOR[state] }}>
        {showViseme ? viseme : state}
      </div>
    </div>
  );
}
