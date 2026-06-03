// Sanity script for the VRM viseme mapping. Run with:
//   npx tsx src/avatar/vrmVisemeMapping.test.ts
// from app/. Throws on the first failure.

import { MOUTH_PRESETS, visemeToVrmWeights } from "./vrmVisemeMapping";

function assert(cond: unknown, msg: string) {
  if (!cond) throw new Error(`assertion failed: ${msg}`);
}

// Every output should be a valid weights object with all five presets.
for (const v of ["AA", "IH", "OW", "M", "rest", "", "unknown"]) {
  const w = visemeToVrmWeights(v);
  for (const p of MOUTH_PRESETS) {
    assert(typeof w[p] === "number", `${v}: weight[${p}] not a number`);
    assert(w[p] >= 0 && w[p] <= 1, `${v}: weight[${p}] = ${w[p]} out of [0,1]`);
  }
}

// AA should set 'aa' (and only 'aa').
const aa = visemeToVrmWeights("AA");
assert(aa.aa > 0.5, "AA -> aa weight should be high");
for (const p of MOUTH_PRESETS) {
  if (p !== "aa") assert(aa[p] === 0, `AA -> ${p} should be 0`);
}

// M should be all zeros (closed mouth).
const m = visemeToVrmWeights("M");
for (const p of MOUTH_PRESETS) assert(m[p] === 0, `M -> ${p} should be 0`);

// Case-insensitive.
const lower = visemeToVrmWeights("aa");
assert(lower.aa === aa.aa, "case-insensitive AA");

console.log("vrmVisemeMapping.test.ts: all assertions passed");
