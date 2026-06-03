// Maps Preston-Blair visemes (the ones our aligner emits) to Cubism 4
// mouth parameters. Most Live2D 4 models expose ParamMouthOpenY (0..1)
// for mouth openness and ParamMouthForm (-1..1) for shape (round vs wide).
//
// Pure function so tests don't need pixi/canvas.

export type MouthParams = Record<string, number>;

const _NEUTRAL: MouthParams = { ParamMouthOpenY: 0, ParamMouthForm: 0 };

export function visemeToMouthParams(viseme: string): MouthParams {
  switch ((viseme ?? "").toUpperCase()) {
    // Open vowels — big mouth, wide.
    case "AA":
    case "AO":
      return { ParamMouthOpenY: 1.0, ParamMouthForm: 0.4 };
    case "AE":
      return { ParamMouthOpenY: 0.85, ParamMouthForm: 0.6 };
    case "AH":
    case "ER":
      return { ParamMouthOpenY: 0.5, ParamMouthForm: 0.2 };

    // Mid vowels.
    case "EH":
    case "EY":
      return { ParamMouthOpenY: 0.45, ParamMouthForm: 0.5 };

    // Closed front vowels — small mouth, wide smile.
    case "IH":
    case "IY":
      return { ParamMouthOpenY: 0.2, ParamMouthForm: 1.0 };

    // Round back vowels — small mouth, pursed.
    case "OW":
    case "OY":
      return { ParamMouthOpenY: 0.55, ParamMouthForm: -0.6 };
    case "UH":
    case "UW":
      return { ParamMouthOpenY: 0.3, ParamMouthForm: -1.0 };

    // Bilabials — lips together.
    case "M":
      return { ParamMouthOpenY: 0, ParamMouthForm: 0 };

    // Labio-dentals — teeth-on-lip, tiny opening.
    case "F":
      return { ParamMouthOpenY: 0.12, ParamMouthForm: 0.3 };

    // Interdentals — tongue out, small open.
    case "TH":
      return { ParamMouthOpenY: 0.3, ParamMouthForm: 0.2 };

    // Sibilants — slight smile, near-closed.
    case "S":
      return { ParamMouthOpenY: 0.18, ParamMouthForm: 0.7 };

    // Alveolar / velar stops — small open.
    case "T":
      return { ParamMouthOpenY: 0.3, ParamMouthForm: 0.2 };

    case "L":
      return { ParamMouthOpenY: 0.4, ParamMouthForm: 0.4 };
    case "R":
      return { ParamMouthOpenY: 0.4, ParamMouthForm: -0.2 };

    case "REST":
    default:
      return { ..._NEUTRAL };
  }
}
