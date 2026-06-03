// Maps Preston-Blair visemes (what our aligner emits) to VRM expression
// preset names + weights. The VRM standard defines five mouth presets —
// aa / ih / ou / ee / oh — plus blink / emotions.
//
// We only ever drive one mouth preset at a time and zero the rest, so the
// caller can blindly iterate `MOUTH_PRESETS` setting each to the returned
// value (default 0).
//
// Pure function — tests don't need three.js.

export type VrmMouthWeights = {
  aa: number;
  ih: number;
  ou: number;
  ee: number;
  oh: number;
};

export const MOUTH_PRESETS: ReadonlyArray<keyof VrmMouthWeights> = [
  "aa",
  "ih",
  "ou",
  "ee",
  "oh",
];

const _ZERO: VrmMouthWeights = { aa: 0, ih: 0, ou: 0, ee: 0, oh: 0 };

function set(p: keyof VrmMouthWeights, w: number): VrmMouthWeights {
  return { ..._ZERO, [p]: w };
}

export function visemeToVrmWeights(viseme: string): VrmMouthWeights {
  switch ((viseme ?? "").toUpperCase()) {
    case "AA":
    case "AO":
      return set("aa", 1.0);
    case "AE":
      return set("aa", 0.85);
    case "AH":
    case "ER":
      return set("aa", 0.5);

    case "EH":
    case "EY":
      return set("ee", 0.6);

    case "IH":
    case "IY":
      return set("ih", 0.7);

    case "OW":
    case "OY":
      return set("oh", 0.8);
    case "UH":
    case "UW":
      return set("ou", 0.9);

    // Bilabials — lips together, no mouth shape.
    case "M":
      return _ZERO;

    // Labio-dentals — slight ih (teeth-on-lip-ish).
    case "F":
      return set("ih", 0.25);

    case "TH":
      return set("ih", 0.4);

    // Sibilants.
    case "S":
      return set("ih", 0.45);

    // Alveolar / velar stops.
    case "T":
      return set("ih", 0.4);

    case "L":
      return set("aa", 0.45);
    case "R":
      return set("ou", 0.5);

    case "REST":
    default:
      return _ZERO;
  }
}
