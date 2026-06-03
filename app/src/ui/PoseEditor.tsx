import { useEffect, useState } from "react";

import {
  EDITABLE_GROUPS,
  POSES,
  resolvePoseRotations,
  type CustomPose,
} from "../avatar/vrmPoses";
import { useStore } from "../store/store";

type Patch = Record<string, unknown>;

type Rotations = Record<string, [number, number, number]>;

const AXES: { key: 0 | 1 | 2; label: string }[] = [
  { key: 0, label: "X" },
  { key: 1, label: "Y" },
  { key: 2, label: "Z" },
];

const DEG = 180 / Math.PI;

// Stable empty array so the Zustand selector never returns a fresh reference
// (which would retrigger useSyncExternalStore every render → infinite loop).
const NO_CUSTOM_POSES: CustomPose[] = [];

function slug(label: string): string {
  const base = label
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");
  return `custom_${base || "pose"}`;
}

// Build a full draft (every editable bone present) from a partial rotation map.
function seedDraft(rot: Record<string, [number, number, number]>): Rotations {
  const out: Rotations = {};
  for (const group of EDITABLE_GROUPS) {
    for (const { bone } of group.bones) {
      const r = rot[bone];
      out[bone] = r ? [r[0], r[1], r[2]] : [0, 0, 0];
    }
  }
  return out;
}

type PoseEditorProps = {
  onSet: (patch: Patch) => void;
};

export function PoseEditor({ onSet }: PoseEditorProps) {
  const setLiveRotations = useStore((s) => s.setLiveRotations);
  const poseId = useStore((s) =>
    String((s.config.avatar as Record<string, unknown> | undefined)?.pose ?? "arms_down"),
  );
  const avatarMode = useStore((s) =>
    String((s.config.avatar as Record<string, unknown> | undefined)?.mode ?? "stage"),
  );
  const customPoses =
    useStore((s) => {
      const avatar = s.config.avatar as Record<string, unknown> | undefined;
      return avatar?.custom_poses as CustomPose[] | undefined;
    }) ?? NO_CUSTOM_POSES;

  const [draft, setDraft] = useState<Rotations>(() =>
    seedDraft(resolvePoseRotations(poseId, customPoses)),
  );
  const [name, setName] = useState(() => {
    const cur = customPoses.find((p) => p.id === poseId);
    return cur ? cur.label : "My pose";
  });

  // Seed the draft from the current resting pose on mount and push it live so
  // the sliders are immediately driving the avatar. Clear the live override on
  // unmount (leaving the tab) so the avatar falls back to the saved pose.
  useEffect(() => {
    const seeded = seedDraft(resolvePoseRotations(poseId, customPoses));
    setDraft(seeded);
    setLiveRotations(seeded);
    return () => setLiveRotations(null);
    // Mount/unmount only — re-seeding on every poseId change would fight the
    // user's in-progress edits. Use "Start from" to reseed deliberately.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function loadFrom(id: string) {
    const seeded = seedDraft(resolvePoseRotations(id, customPoses));
    setDraft(seeded);
    setLiveRotations(seeded);
    const cur = customPoses.find((p) => p.id === id);
    if (cur) setName(cur.label);
  }

  function setAxis(bone: string, axis: 0 | 1 | 2, radians: number) {
    setDraft((prev) => {
      const cur = prev[bone] ?? [0, 0, 0];
      const next: [number, number, number] = [cur[0], cur[1], cur[2]];
      next[axis] = radians;
      const updated = { ...prev, [bone]: next };
      setLiveRotations(updated);
      return updated;
    });
  }

  function resetAll() {
    const zeroed = seedDraft({});
    setDraft(zeroed);
    setLiveRotations(zeroed);
  }

  function save() {
    const label = name.trim() || "My pose";
    const id = slug(label);
    const entry: CustomPose = { id, label, custom: true, rotations: draft };
    // Replace an existing custom pose with the same id, else append. Sending
    // the full list (config deep-merge replaces lists wholesale) and setting
    // `pose` to the new id makes the Settings dropdown refresh via config.state.
    const others = customPoses.filter((p) => p.id !== id);
    const next = [...others, entry];
    onSet({ avatar: { custom_poses: next, pose: id } });
  }

  function deletePose(id: string) {
    const next = customPoses.filter((p) => p.id !== id);
    const patch: Patch = { avatar: { custom_poses: next } };
    if (poseId === id) (patch.avatar as Patch).pose = "arms_down";
    onSet(patch);
  }

  if (avatarMode !== "vrm") {
    return (
      <div className="pose-tab">
        <h2>Pose creator</h2>
        <p className="hint">
          The pose creator only applies to the VRM avatar. Switch{" "}
          <strong>Avatar mode</strong> to <strong>VRM (3D)</strong> in Settings
          and load a model first.
        </p>
      </div>
    );
  }

  return (
    <div className="pose-tab">
      <h2>Pose creator</h2>
      <p className="hint">
        Drag the sliders to move the avatar in real time (angles in degrees).
        When it looks right, name it and save — it'll appear in the{" "}
        <strong>Resting pose</strong> dropdown in Settings.
      </p>

      <div className="field">
        <label>Start from</label>
        <select value="" onChange={(e) => e.target.value && loadFrom(e.target.value)}>
          <option value="">— load a pose into the editor —</option>
          <optgroup label="Built-in">
            {POSES.map((p) => (
              <option key={p.id} value={p.id}>
                {p.label}
              </option>
            ))}
          </optgroup>
          {customPoses.length > 0 ? (
            <optgroup label="Your poses">
              {customPoses.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.label}
                </option>
              ))}
            </optgroup>
          ) : null}
        </select>
      </div>

      {EDITABLE_GROUPS.map((group) => (
        <div key={group.name} className="bone-group">
          <div className="bone-group-title">{group.name}</div>
          {group.bones.map(({ bone, label }) => (
            <div key={bone} className="bone-row">
              <div className="bone-label">{label}</div>
              <div className="bone-axes">
                {AXES.map(({ key, label: axisLabel }) => {
                  const radians = draft[bone]?.[key] ?? 0;
                  const deg = Math.round(radians * DEG);
                  return (
                    <div key={axisLabel} className="axis-row">
                      <span className="axis-label">{axisLabel}</span>
                      <input
                        type="range"
                        min={-180}
                        max={180}
                        step={1}
                        value={deg}
                        onChange={(e) =>
                          setAxis(bone, key, Number(e.target.value) / DEG)
                        }
                      />
                      <span className="axis-val">{deg}°</span>
                    </div>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      ))}

      <div className="pose-save-row">
        <button type="button" className="browse-btn" onClick={resetAll}>
          Reset to T-pose
        </button>
        <input
          type="text"
          className="pose-name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="Pose name"
        />
        <button type="button" className="save-pose-btn" onClick={save}>
          Save pose
        </button>
      </div>
      <span className="field-hint">
        Saving under an existing custom name overwrites it.
      </span>

      {customPoses.length > 0 ? (
        <div className="custom-pose-list">
          <div className="field-hint">Your saved poses:</div>
          {customPoses.map((p) => (
            <div key={p.id} className="custom-pose-item">
              <button
                type="button"
                className={`link-btn${poseId === p.id ? " active" : ""}`}
                onClick={() => onSet({ avatar: { pose: p.id } })}
              >
                {p.label}
                {poseId === p.id ? " ✓" : ""}
              </button>
              <button
                type="button"
                className="del-pose-btn"
                title="Delete pose"
                onClick={() => deletePose(p.id)}
              >
                ✕
              </button>
            </div>
          ))}
        </div>
      ) : null}
    </div>
  );
}
