/** High-speed 32-bit SWAR popcount and compact bitmask storage for compatibility calculation. */

/**
 * Fast 32-bit population count (SWAR algorithm).
 * Compiled directly to tight integer ops by V8/SpiderMonkey/JavaScriptCore JIT.
 */
export function popcnt32(v: number): number {
  v = v - ((v >>> 1) & 0x55555555);
  v = (v & 0x33333333) + ((v >>> 2) & 0x33333333);
  return (((v + (v >>> 4)) & 0x0f0f0f0f) * 0x01010101) >>> 24;
}

export interface WeightDeltaMask {
  readonly delta: number;
  readonly words: Uint32Array;
}

export interface CompactBitMaskSet {
  readonly wordsPerMask: number;
  /** Flat array of length characterCount * wordsPerMask */
  readonly masks: Uint32Array;
  /** Bit indices where character has any bit set (quick zero skip) */
  readonly nonZero: Uint8Array;
  /** Weight deltas (w - 1) and their bitmasks for w != 1 */
  readonly deltas: readonly WeightDeltaMask[];
}

/**
 * Unicode code-point comparison matching Python's str ordering (<).
 */
export function compareCodePoint(a: string, b: string): number {
  if (a === b) return 0;
  return a < b ? -1 : 1;
}

/**
 * Build frequency-pruned compact 32-bit word bitmasks and weight-delta masks.
 * Mirrors Python CompatibilitySearcher._build_bitmasks().
 */
export function buildCompactBitMasks(
  characters: readonly string[],
  characterData: Map<string, Set<string>>,
  elementScores: Map<string, number>,
  freq: Map<string, number>,
  minFreq: number,
): CompactBitMaskSet {
  const filtered: string[] = [];
  for (const [elem, count] of freq) {
    if (count >= minFreq) {
      filtered.push(elem);
    }
  }

  // Sort deterministically: non-unit weights first, then by weight asc, then element name
  filtered.sort((a, b) => {
    const wa = elementScores.get(a) ?? 1;
    const wb = elementScores.get(b) ?? 1;
    const aIsOne = wa === 1 ? 1 : 0;
    const bIsOne = wb === 1 ? 1 : 0;
    if (aIsOne !== bIsOne) return aIsOne - bIsOne;
    if (wa !== wb) return wa - wb;
    return compareCodePoint(a, b);
  });

  const elemToBit = new Map<string, number>();
  for (let idx = 0; idx < filtered.length; idx++) {
    elemToBit.set(filtered[idx], idx);
  }

  const wordsPerMask = Math.max(1, Math.ceil(filtered.length / 32));

  // Group non-unit weight elements into delta masks
  const weightMap = new Map<number, Uint32Array>();
  for (let idx = 0; idx < filtered.length; idx++) {
    const w = elementScores.get(filtered[idx]) ?? 1;
    if (w !== 1) {
      let arr = weightMap.get(w);
      if (!arr) {
        arr = new Uint32Array(wordsPerMask);
        weightMap.set(w, arr);
      }
      arr[idx >>> 5] |= 1 << (idx & 31);
    }
  }

  const sortedWeights = Array.from(weightMap.keys()).sort((a, b) => a - b);
  const deltas: WeightDeltaMask[] = sortedWeights.map((w) => ({
    delta: w - 1,
    words: weightMap.get(w)!,
  }));

  const n = characters.length;
  const masks = new Uint32Array(n * wordsPerMask);
  const nonZero = new Uint8Array(n);

  for (let cIdx = 0; cIdx < n; cIdx++) {
    const elems = characterData.get(characters[cIdx]);
    if (!elems) continue;
    const base = cIdx * wordsPerMask;
    let hasAny = 0;
    for (const elem of elems) {
      const bit = elemToBit.get(elem);
      if (bit !== undefined) {
        masks[base + (bit >>> 5)] |= 1 << (bit & 31);
        hasAny = 1;
      }
    }
    nonZero[cIdx] = hasAny;
  }

  return { wordsPerMask, masks, nonZero, deltas };
}

/**
 * Score the bitwise intersection of two character masks in a CompactBitMaskSet.
 */
export function scoreIntersectionPair(
  masks: Uint32Array,
  offA: number,
  offB: number,
  wordsPerMask: number,
  deltas: readonly WeightDeltaMask[],
): number {
  let score = 0;
  const dLen = deltas.length;

  for (let w = 0; w < wordsPerMask; w++) {
    const m = masks[offA + w] & masks[offB + w];
    if (m === 0) continue;
    score += popcnt32(m);
    for (let d = 0; d < dLen; d++) {
      const sub = m & deltas[d].words[w];
      if (sub !== 0) {
        score += deltas[d].delta * popcnt32(sub);
      }
    }
  }
  return score;
}

/**
 * Score a standalone mask array (length === wordsPerMask) against deltas.
 */
export function scoreMaskWords(
  maskWords: Uint32Array,
  wordsPerMask: number,
  deltas: readonly WeightDeltaMask[],
): number {
  let score = 0;
  const dLen = deltas.length;
  for (let w = 0; w < wordsPerMask; w++) {
    const m = maskWords[w];
    if (m === 0) continue;
    score += popcnt32(m);
    for (let d = 0; d < dLen; d++) {
      const sub = m & deltas[d].words[w];
      if (sub !== 0) {
        score += deltas[d].delta * popcnt32(sub);
      }
    }
  }
  return score;
}
