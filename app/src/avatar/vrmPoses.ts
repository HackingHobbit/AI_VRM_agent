// Named rest poses for a VRM avatar.
//
// A pose is a map from `VRMHumanBoneName` to a local Euler rotation (radians,
// XYZ order). Values are applied to the *normalized* humanoid bones, so the
// same numbers behave roughly the same across VRM 0.x and 1.x models.
//
// SIGN CONVENTION
// ───────────────
// Out-of-the-box VRM files ship in T-pose (arms horizontal along ±X). To drop
// the arms to the sides we rotate the upper arms about their local Z axis.
// There are two conventions in the wild, and which one a model uses depends on
// how its rig was authored/exported:
//
//   "default"  → left arm lowers on +Z, right arm lowers on -Z
//   "mirrored" → left arm lowers on -Z, right arm lowers on +Z   ← our test model
//
// Every pose below is authored in the MIRRORED convention because that's what
// the bundled test VRM uses (arms correctly drop with leftUpperArm.z < 0). If
// you load a model that *raises* its arms instead, switch to the
// `*_default_axes` variant of "arms by side" — or flip the sign of every
// upperArm.z / lowerArm.y in a new pose entry.
//
// FOREARM (elbow) ROTATIONS
// ─────────────────────────
// With the upper arm pointing down, the forearm also points down. Rotating the
// lowerArm about its local Y swings the hand forward + across the body (toward
// the centerline); a small X tilt lifts the hand. These are tuned by eye and
// may want a nudge per model — they're intentionally conservative.

import type { VRMHumanBoneName } from "@pixiv/three-vrm";

export type PoseRotations = Partial<Record<VRMHumanBoneName, [number, number, number]>>;

export interface PoseDef {
  /** Stable id stored in config. */
  id: string;
  /** Human-readable label for the Settings dropdown. */
  label: string;
  /** Optional one-line description shown beneath the dropdown. */
  hint?: string;
  rotations: PoseRotations;
}

// ~72° drop from horizontal — arms fall to the sides but stay a touch off the
// body so they don't clip the torso.
const ARM_DROP = 1.25;

export const POSES: PoseDef[] = [
  {
    id: "arms_down",
    label: "Arms by side",
    hint: "Default natural standing pose (mirrored-axis convention).",
    rotations: {
      leftUpperArm: [0, 0, -ARM_DROP],
      rightUpperArm: [0, 0, ARM_DROP],
      // Slight elbow bend so arms aren't ramrod straight.
      leftLowerArm: [0, -0.15, 0],
      rightLowerArm: [0, 0.15, 0],
    },
  },
  {
    id: "arms_down_default_axes",
    label: "Arms by side (default axes)",
    hint: "Use this if `Arms by side` RAISES the arms — that model uses the opposite Z convention.",
    rotations: {
      leftUpperArm: [0, 0, ARM_DROP],
      rightUpperArm: [0, 0, -ARM_DROP],
      leftLowerArm: [0, 0.15, 0],
      rightLowerArm: [0, -0.15, 0],
    },
  },
  {
    id: "hands_on_hips",
    label: "Hands on hips",
    hint: "Arms down, forearms swung forward to rest at the front of the hips.",
    rotations: {
      // Arms nearly fully down (elbows at hip height), a touch of flare.
      leftUpperArm: [0, 0, -1.2],
      rightUpperArm: [0, 0, 1.2],
      // Forearms swing ~75° forward so the hands come to the front of the hips.
      // (This rig: left forearm swings forward on -Y, right on +Y.)
      leftLowerArm: [0, -1.3, 0],
      rightLowerArm: [0, 1.3, 0],
    },
  },
  {
    id: "arms_crossed",
    label: "Arms crossed",
    hint: "Arms down, forearms folded up and across the torso.",
    rotations: {
      leftUpperArm: [0, 0, -1.1],
      rightUpperArm: [0, 0, 1.1],
      // Swing the forearms well past horizontal (~120°) so they rise and fold
      // across the front of the body.
      leftLowerArm: [0, -2.1, 0],
      rightLowerArm: [0, 2.1, 0],
    },
  },
  {
    id: "thinking",
    label: "Thinking (hand to chin)",
    hint: "Left arm relaxed, right forearm raised toward the face.",
    rotations: {
      leftUpperArm: [0, 0, -ARM_DROP],
      leftLowerArm: [0, -0.15, 0],
      // Right arm down but adducted slightly inward (z > drop) so the elbow
      // tucks toward the body, then the forearm swings forward + up toward the
      // chin.
      rightUpperArm: [0, 0, 1.35],
      rightLowerArm: [0, 2.2, 0],
    },
  },
  {
    id: "presenting",
    label: "Presenting (right arm out)",
    hint: "Left arm relaxed, right arm opened forward in a presenting gesture.",
    rotations: {
      leftUpperArm: [0, 0, -ARM_DROP],
      leftLowerArm: [0, -0.15, 0],
      // Right arm partway down, forearm swung forward so the open hand gestures
      // out in front.
      rightUpperArm: [0, 0, 0.9],
      rightLowerArm: [0, 0.9, 0],
    },
  },
  {
    id: "t_pose",
    label: "T-pose (raw)",
    hint: "No rotations applied — useful as a debug baseline.",
    rotations: {},
  },
];

const POSE_BY_ID = new Map(POSES.map((p) => [p.id, p]));

export function getPose(id: string): PoseDef {
  return POSE_BY_ID.get(id) ?? POSES[0];
}

// A user-authored pose, stored in config under avatar.custom_poses. Same shape
// as PoseDef but flagged so the UI can offer edit/delete.
export interface CustomPose extends PoseDef {
  custom: true;
}

/** Bones exposed in the pose editor, grouped for display. Each bone gets
 *  X/Y/Z sliders. */
export const EDITABLE_BONES: {
  bone: VRMHumanBoneName;
  label: string;
  group: string;
}[] = [
  // Head & torso. `spine` is the lower torso (waist); `chest` the upper.
  { group: "Head & torso", bone: "head", label: "Head" },
  { group: "Head & torso", bone: "neck", label: "Neck" },
  { group: "Head & torso", bone: "chest", label: "Chest" },
  { group: "Head & torso", bone: "spine", label: "Waist" },
  // Arms.
  { group: "Arms", bone: "rightUpperArm", label: "R upper arm" },
  { group: "Arms", bone: "rightLowerArm", label: "R forearm" },
  { group: "Arms", bone: "rightHand", label: "R hand" },
  { group: "Arms", bone: "leftUpperArm", label: "L upper arm" },
  { group: "Arms", bone: "leftLowerArm", label: "L forearm" },
  { group: "Arms", bone: "leftHand", label: "L hand" },
  // Legs.
  { group: "Legs", bone: "rightUpperLeg", label: "R thigh" },
  { group: "Legs", bone: "rightLowerLeg", label: "R shin" },
  { group: "Legs", bone: "rightFoot", label: "R foot" },
  { group: "Legs", bone: "leftUpperLeg", label: "L thigh" },
  { group: "Legs", bone: "leftLowerLeg", label: "L shin" },
  { group: "Legs", bone: "leftFoot", label: "L foot" },
];

/** Editable bone groups in display order, with their member bones. */
export const EDITABLE_GROUPS: { name: string; bones: typeof EDITABLE_BONES }[] =
  (() => {
    const order: string[] = [];
    const byGroup = new Map<string, typeof EDITABLE_BONES>();
    for (const entry of EDITABLE_BONES) {
      if (!byGroup.has(entry.group)) {
        byGroup.set(entry.group, []);
        order.push(entry.group);
      }
      byGroup.get(entry.group)!.push(entry);
    }
    return order.map((name) => ({ name, bones: byGroup.get(name)! }));
  })();

/** Union of every bone the editor or any built-in pose can touch. VRMStage
 *  resets all of these to identity before applying a pose, so switching poses
 *  never leaves a stale joint behind. */
export const ALL_POSED_BONES: VRMHumanBoneName[] = Array.from(
  new Set([
    ...POSES.flatMap((p) => Object.keys(p.rotations) as VRMHumanBoneName[]),
    ...EDITABLE_BONES.map((e) => e.bone),
  ]),
);

/** Resolve a pose id against the built-ins plus any user-authored poses,
 *  returning the raw rotation map to apply. Falls back to the default pose. */
export function resolvePoseRotations(
  id: string,
  customPoses: CustomPose[],
): PoseRotations {
  const custom = customPoses.find((p) => p.id === id);
  if (custom) return custom.rotations;
  return getPose(id).rotations;
}
