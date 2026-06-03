// Vitest-compatible test for the viseme→mouth-param mapping. Pure function;
// runs without pixi/canvas. We don't have vitest wired into the project yet,
// so this file is a sanity script — `npm exec tsx visemeMapping.test.ts` from
// app/ runs through and throws on the first failure.

import { visemeToMouthParams } from "./visemeMapping";

function assertEqual<T>(actual: T, expected: T, label: string) {
  const a = JSON.stringify(actual);
  const e = JSON.stringify(expected);
  if (a !== e) throw new Error(`${label}: expected ${e}, got ${a}`);
}

function assertCloses(viseme: string) {
  const params = visemeToMouthParams(viseme);
  if ((params.ParamMouthOpenY ?? 0) !== 0) {
    throw new Error(`${viseme}: expected ParamMouthOpenY=0, got ${params.ParamMouthOpenY}`);
  }
}

assertCloses("M");
assertCloses("rest");
assertCloses("");          // unknown → neutral
assertCloses("UNKNOWN");   // unknown → neutral

// Open vowels should open the mouth.
const aa = visemeToMouthParams("AA");
if ((aa.ParamMouthOpenY ?? 0) < 0.5) throw new Error(`AA should open mouth, got ${aa.ParamMouthOpenY}`);

// Case-insensitive.
assertEqual(visemeToMouthParams("aa"), visemeToMouthParams("AA"), "case-insensitive");

// IY (small smile) and UW (small pursed) should have opposite ParamMouthForm signs.
const iy = visemeToMouthParams("IY");
const uw = visemeToMouthParams("UW");
if (Math.sign(iy.ParamMouthForm ?? 0) === Math.sign(uw.ParamMouthForm ?? 0)) {
  throw new Error(`IY and UW should have opposite ParamMouthForm signs`);
}

console.log("visemeMapping.test.ts: all assertions passed");
