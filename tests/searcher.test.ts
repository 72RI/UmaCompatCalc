import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { DEFAULT_G1_RACES } from "../src/data";
import {
  CompatibilitySearcher,
  diffCharaData,
  getScoreRank,
  normalizeG1RaceName,
  parseCharaData,
  validateBoardSelection,
  type SlotNodeId,
} from "../src/engine";

interface GoldenWorkload {
  name: string;
  params: {
    root: string;
    fixedNodes: Record<string, string>;
    allowDuplicates: boolean;
    maxResults: number;
    maxPerParent: number | null;
    domainNodes: Record<string, string[]>;
    useRaceBonus: boolean;
    excluded: string[];
  };
  expected: Array<{
    score: number;
    assignment: string[];
  }>;
}

interface GoldenFixture {
  characterCount: number;
  elementScoreCount: number;
  firstCharacters: string[];
  lastCharacters: string[];
  samples1d: Array<[string, number]>;
  samples2d: Array<[string, string, number]>;
  samples3d: Array<[string, string, string, number]>;
  samples4d: Array<[string[], number]>;
  samplesRaceBonus: Array<[string, string, number]>;
  workloads: GoldenWorkload[];
  allTop1W2: Record<string, number>;
}

const goldenSourceKt = readFileSync(
  resolve(process.cwd(), "tests/fixtures/source-golden.kt"),
  "utf-8",
);
const liveSourceKt = readFileSync(
  resolve(process.cwd(), "public/data/source.kt"),
  "utf-8",
);
const golden: GoldenFixture = JSON.parse(
  readFileSync(resolve(process.cwd(), "tests/fixtures/golden.json"), "utf-8"),
);

describe("CompatibilitySearcher - Python 3.15 Golden Parity", () => {
  const searcher = new CompatibilitySearcher(goldenSourceKt, DEFAULT_G1_RACES);

  it("parses Source.kt with identical character and element counts", () => {
    expect(searcher.characters.length).toBe(golden.characterCount);
    expect(searcher.elementScores.size).toBe(golden.elementScoreCount);
    expect(searcher.characters.slice(0, 5)).toEqual(golden.firstCharacters);
    expect(searcher.characters.slice(-5)).toEqual(golden.lastCharacters);
  });

  it("matches 1D, 2D, 3D, and 4D compatibility scores 100%", () => {
    for (const [c, expected] of golden.samples1d) {
      expect(searcher.commonElementsScore([c]), `1D ${c}`).toBe(expected);
    }
    for (const [c1, c2, expected] of golden.samples2d) {
      expect(searcher.commonElementsScore([c1, c2]), `2D ${c1}+${c2}`).toBe(expected);
    }
    for (const [c1, c2, c3, expected] of golden.samples3d) {
      expect(
        searcher.commonElementsScore([c1, c2, c3]),
        `3D ${c1}+${c2}+${c3}`,
      ).toBe(expected);
    }
    for (const [group, expected] of golden.samples4d) {
      expect(
        searcher.commonElementsScore(group),
        `4D ${group.join("+")}`,
      ).toBe(expected);
    }
  });

  it("normalizes Classic/Senior G1 race suffixes and matches exact game spec across all pairs", () => {
    expect(normalizeG1RaceName("有馬記念（クラシック級）")).toBe("有馬記念");
    expect(normalizeG1RaceName("有馬記念（シニア級）")).toBe("有馬記念");
    expect(normalizeG1RaceName("天皇賞（秋）（クラシック級）")).toBe("天皇賞（秋）");
    expect(normalizeG1RaceName("日本ダービー")).toBe("日本ダービー");

    searcher.setUseRaceBonus(true);

    // Over-counting fix: both win Classic & Senior Sprinters S and Mile CS -> 4 unique G1s = 12pt (not 18pt)
    expect(searcher.getCommonRaces("ヒシアケボノ", "ビコーペガサス")).toEqual([
      "スプリンターズステークス",
      "マイルチャンピオンシップ",
      "安田記念",
      "高松宮記念",
    ]);
    expect(searcher.getRaceBonus("ヒシアケボノ", "ビコーペガサス")).toBe(12);

    // Under-counting fix: cross-grade wins (JC, Tenno Sho Autumn, Arima Kinen) + Takarazuka + Derby -> 5 G1s = 15pt (not 6pt)
    expect(searcher.getCommonRaces("ノーリーズン", "フェノーメノ")).toEqual([
      "ジャパンカップ",
      "天皇賞（秋）",
      "宝塚記念",
      "日本ダービー",
      "有馬記念",
    ]);
    expect(searcher.getRaceBonus("ノーリーズン", "フェノーメノ")).toBe(15);

    // Exhaustive verification across all 9,180 pairs against independent normalized Set intersection
    const normMap = new Map<string, Set<string>>();
    for (const [c, races] of Object.entries(DEFAULT_G1_RACES)) {
      normMap.set(c, new Set(races.map(normalizeG1RaceName)));
    }
    const g1Chars = Object.keys(DEFAULT_G1_RACES);
    for (let i = 0; i < g1Chars.length; i++) {
      const s1 = normMap.get(g1Chars[i])!;
      for (let j = i + 1; j < g1Chars.length; j++) {
        const s2 = normMap.get(g1Chars[j])!;
        let common = 0;
        for (const r of s1) {
          if (s2.has(r)) common++;
        }
        expect(
          searcher.getRaceBonus(g1Chars[i], g1Chars[j]),
          `Normalized RB ${g1Chars[i]}+${g1Chars[j]}`,
        ).toBe(common * 3);
      }
    }

    searcher.setUseRaceBonus(false);
    expect(searcher.getRaceBonus(golden.firstCharacters[0], golden.firstCharacters[1])).toBe(0);
  });

  it("matches all non-RB Python 3.15 workloads bit-for-bit and validates normalized RB workloads", () => {
    for (const wl of golden.workloads) {
      if (wl.params.excluded.length > 0) {
        searcher.setExcludedCharacters(wl.params.excluded, "golden-test");
      } else {
        searcher.clearExcludedCharacters();
      }

      const partialNodes: Partial<Record<SlotNodeId, string>> = {};
      for (const [k, v] of Object.entries(wl.params.fixedNodes)) {
        partialNodes[Number(k) as SlotNodeId] = v;
      }
      const domainNodes: Partial<Record<SlotNodeId, string[]>> = {};
      for (const [k, v] of Object.entries(wl.params.domainNodes)) {
        domainNodes[Number(k) as SlotNodeId] = v;
      }

      const actual = searcher.searchPuzzlePath({
        rootCharacter: wl.params.root,
        partialNodes,
        allowDuplicates: wl.params.allowDuplicates,
        maxResults: wl.params.maxResults,
        maxPerParent: wl.params.maxPerParent,
        domainNodes,
        useRaceBonus: wl.params.useRaceBonus,
      });

      if (!wl.params.useRaceBonus) {
        // Non-RB workloads must match Python 3.15 Golden Fixture 100% bit-for-bit
        expect(actual.length, `${wl.name} length`).toBe(wl.expected.length);
        expect(actual, `${wl.name} exact results`).toEqual(wl.expected);
      } else {
        // Normalized RB workloads: verify descending scores, constraints, and exact breakdown totals
        expect(actual.length, `${wl.name} non-empty`).toBeGreaterThan(0);
        expect(actual.length, `${wl.name} <= maxResults`).toBeLessThanOrEqual(wl.params.maxResults);
        for (let idx = 0; idx < actual.length; idx++) {
          const item = actual[idx];
          if (idx > 0) {
            expect(actual[idx - 1].score).toBeGreaterThanOrEqual(item.score);
          }
          if (!wl.params.allowDuplicates) {
            expect(new Set(item.assignment).size, `${wl.name} unique 7`).toBe(7);
          }
          const bd = searcher.calculateTreeBreakdown(item.assignment, true);
          expect(bd.total, `${wl.name}[${idx}] breakdown total`).toBe(item.score);
        }
      }

      if (actual.length > 0) {
        const bd = searcher.calculateTreeBreakdown(
          actual[0].assignment,
          wl.params.useRaceBonus,
        );
        expect(bd.total, `${wl.name} top breakdown total`).toBe(actual[0].score);
      }
    }
    searcher.clearExcludedCharacters();
  });

  it("validates normalized W2 top-1 for ALL 137 characters and benchmarks speed", () => {
    const fresh = new CompatibilitySearcher(goldenSourceKt, DEFAULT_G1_RACES);
    const t0 = performance.now();
    let hokkoTopScore = -1;
    let changedCount = 0;
    for (const [chara, legacyScore] of Object.entries(golden.allTop1W2)) {
      const res = fresh.searchPuzzlePath({
        rootCharacter: chara,
        allowDuplicates: false,
        maxResults: 1,
        maxPerParent: 1,
        useRaceBonus: true,
      });
      expect(res.length, `All-137 W2 top1 exists: ${chara}`).toBe(1);
      const top = res[0];
      expect(new Set(top.assignment).size, `All-137 W2 unique 7: ${chara}`).toBe(7);
      const bd = fresh.calculateTreeBreakdown(top.assignment, true);
      expect(bd.total, `All-137 W2 breakdown: ${chara}`).toBe(top.score);
      if (top.score !== legacyScore) changedCount++;
      if (chara === "ホッコータルマエ") hokkoTopScore = top.score;
    }
    const elapsedMs = performance.now() - t0;
    const avgMs = elapsedMs / Object.keys(golden.allTop1W2).length;
    console.log(
      `[Benchmark] All ${Object.keys(golden.allTop1W2).length} chars normalized W2: ${elapsedMs.toFixed(1)} ms total (${avgMs.toFixed(2)} ms/query), scores changed vs legacy: ${changedCount}/137, Hokko=${hokkoTopScore}`,
    );
    expect(hokkoTopScore).toBeGreaterThan(0);
  });

  it("detects added and updated characters via diffCharaData", () => {
    const oldMap = parseCharaData(goldenSourceKt);
    const modified = new Map(oldMap);
    const firstKey = Array.from(oldMap.keys())[0];
    modified.set(firstKey, new Set([...oldMap.get(firstKey)!, "__NEW_ELEMENT__"]));
    modified.set("テスト新ウマ娘", new Set(["芝", "マイル"]));

    const diff = diffCharaData(oldMap, modified);
    expect(diff.addedCharacters).toEqual(["テスト新ウマ娘"]);
    expect(diff.updatedCharacters).toEqual([firstKey]);
  });

  it("validates board duplicate groups and score ranks", () => {
    const ok = validateBoardSelection({
      "0,0": "スペシャルウィーク",
      "0,1": "トウカイテイオー",
      "2,1": "オグリキャップ",
    });
    expect(ok.isValid).toBe(true);
    expect(ok.errorCells.size).toBe(0);

    const dupParent = validateBoardSelection({
      "0,0": "スペシャルウィーク",
      "0,1": "トウカイテイオー",
      "2,1": "トウカイテイオー",
    });
    expect(dupParent.isValid).toBe(false);
    expect(dupParent.errorCells.has("0,1")).toBe(true);
    expect(dupParent.errorCells.has("2,1")).toBe(true);

    // Cross-branch grandparent duplication is structurally allowed on the board
    const crossGrand = validateBoardSelection({
      "0,0": "スペシャルウィーク",
      "0,2": "トウカイテイオー",
      "2,2": "トウカイテイオー",
    });
    expect(crossGrand.isValid).toBe(true);

    expect(getScoreRank(50)).toBe("triangle");
    expect(getScoreRank(51)).toBe("circle-dot");
    expect(getScoreRank(150)).toBe("circle-dot");
    expect(getScoreRank(151)).toBe("double-circle");
  });

  it("safely normalizes invalid or empty maxResults / maxPerParent inputs", () => {
    const root = golden.firstCharacters[0];
    const nullMaxRes = searcher.searchPuzzlePath({
      rootCharacter: root,
      allowDuplicates: false,
      maxResults: null as unknown as number,
      maxPerParent: NaN,
      useRaceBonus: false,
    });
    expect(nullMaxRes.length).toBe(10);

    const zeroMaxRes = searcher.searchPuzzlePath({
      rootCharacter: root,
      allowDuplicates: false,
      maxResults: 0,
      maxPerParent: 0,
      useRaceBonus: false,
    });
    expect(zeroMaxRes.length).toBe(1);

    const bigMaxRes = searcher.searchPuzzlePath({
      rootCharacter: root,
      allowDuplicates: false,
      maxResults: 300,
      maxPerParent: 5,
      useRaceBonus: true,
    });
    expect(bigMaxRes.length).toBe(300);
    for (let i = 1; i < bigMaxRes.length; i++) {
      expect(bigMaxRes[i - 1].score).toBeGreaterThanOrEqual(bigMaxRes[i].score);
    }
  });

  it("parses and searches the live bundled public/data/source.kt cleanly", () => {
    const live = new CompatibilitySearcher(liveSourceKt, DEFAULT_G1_RACES);
    expect(live.characters.length).toBeGreaterThanOrEqual(golden.characterCount);
    expect(live.elementScores.size).toBeGreaterThan(0);

    const sampleRoot = live.characters[0];
    for (const useRaceBonus of [false, true]) {
      const results = live.searchPuzzlePath({
        rootCharacter: sampleRoot,
        allowDuplicates: false,
        maxResults: 5,
        maxPerParent: 1,
        useRaceBonus,
      });
      expect(results.length).toBe(5);
      for (const r of results) {
        expect(new Set(r.assignment).size).toBe(7);
        const bd = live.calculateTreeBreakdown(r.assignment, useRaceBonus);
        expect(bd.total).toBe(r.score);
      }
    }
  });

  it("deduplicates mirrored parent pairs on single-side domain restrictions and enforces maxPerParent", () => {
    const canonTreeKey = (a: readonly string[]): string => {
      const lG = [a[3], a[4]].sort().join(",");
      const rG = [a[5], a[6]].sort().join(",");
      const left = `${a[1]}(${lG})`;
      const right = `${a[2]}(${rG})`;
      return left < right ? `${left}|${right}` : `${right}|${left}`;
    };

    // 1. Single-side Parent 1 restriction (slot 2 only) with maxPerParent=1
    const domP1 = [
      "オグリキャップ",
      "スペシャルウィーク",
      "コパノリッキー",
      "ワンダーアキュート",
    ];
    const resP1 = searcher.searchPuzzlePath({
      rootCharacter: "ホッコータルマエ",
      domainNodes: { 2: domP1 },
      allowDuplicates: false,
      maxResults: 20,
      maxPerParent: 1,
      useRaceBonus: true,
    });
    expect(resP1.length).toBe(20);
    const seenTrees1 = new Set<string>();
    const pairCounts1 = new Map<string, number>();
    for (let i = 0; i < resP1.length; i++) {
      const r = resP1[i];
      if (i > 0) expect(resP1[i - 1].score).toBeGreaterThanOrEqual(r.score);
      expect(domP1).toContain(r.assignment[1]);
      expect(new Set(r.assignment).size).toBe(7);
      const tKey = canonTreeKey(r.assignment);
      expect(seenTrees1.has(tKey), `duplicate tree: ${tKey}`).toBe(false);
      seenTrees1.add(tKey);
      const pKey = [r.assignment[1], r.assignment[2]].sort().join("|");
      const nextCount = (pairCounts1.get(pKey) ?? 0) + 1;
      expect(nextCount, `maxPerParent=1 exceeded for ${pKey}`).toBeLessThanOrEqual(1);
      pairCounts1.set(pKey, nextCount);
      expect(searcher.calculateTreeBreakdown(r.assignment, true).total).toBe(r.score);
    }

    // 2. Single-side Grand 1 restriction (slot 4 only) with maxPerParent=2
    const domG1 = ["アグネスデジタル", "エスポワールシチー", "フリオーソ"];
    const resG1 = searcher.searchPuzzlePath({
      rootCharacter: "ホッコータルマエ",
      domainNodes: { 4: domG1 },
      allowDuplicates: false,
      maxResults: 20,
      maxPerParent: 2,
      useRaceBonus: false,
    });
    expect(resG1.length).toBe(20);
    const seenTrees2 = new Set<string>();
    const pairCounts2 = new Map<string, number>();
    for (let i = 0; i < resG1.length; i++) {
      const r = resG1[i];
      if (i > 0) expect(resG1[i - 1].score).toBeGreaterThanOrEqual(r.score);
      expect(domG1).toContain(r.assignment[3]);
      const tKey = canonTreeKey(r.assignment);
      expect(seenTrees2.has(tKey), `duplicate tree: ${tKey}`).toBe(false);
      seenTrees2.add(tKey);
      const pKey = [r.assignment[1], r.assignment[2]].sort().join("|");
      const nextCount = (pairCounts2.get(pKey) ?? 0) + 1;
      expect(nextCount, `maxPerParent=2 exceeded for ${pKey}`).toBeLessThanOrEqual(2);
      pairCounts2.set(pKey, nextCount);
      expect(searcher.calculateTreeBreakdown(r.assignment, false).total).toBe(r.score);
    }
  });

  it("preserves exact user-fixed slot positions without leftFirst or grandparent rank swapping", () => {
    // Low-rank char fixed in Parent 2 (slot 3), high-rank char in Grand 2 (slot 5), low-rank in Grand 4 (slot 7)
    const res = searcher.searchPuzzlePath({
      rootCharacter: "ホッコータルマエ",
      partialNodes: {
        3: "アイネスフウジン",
        5: "ワンダーアキュート",
        7: "アグネスデジタル",
      },
      allowDuplicates: false,
      maxResults: 10,
      maxPerParent: 2,
      useRaceBonus: true,
    });
    expect(res.length).toBe(10);
    for (const r of res) {
      expect(r.assignment[2]).toBe("アイネスフウジン");
      expect(r.assignment[4]).toBe("ワンダーアキュート");
      expect(r.assignment[6]).toBe("アグネスデジタル");
      expect(new Set(r.assignment).size).toBe(7);
      expect(searcher.calculateTreeBreakdown(r.assignment, true).total).toBe(r.score);
    }

    // High-rank char fixed in Parent 1 (slot 2) must stay in Parent 1
    const resP1High = searcher.searchPuzzlePath({
      rootCharacter: "ホッコータルマエ",
      partialNodes: { 2: "ワンダーアキュート" },
      allowDuplicates: false,
      maxResults: 10,
      maxPerParent: 1,
      useRaceBonus: false,
    });
    expect(resP1High.length).toBe(10);
    for (const r of resP1High) {
      expect(r.assignment[1]).toBe("ワンダーアキュート");
      expect(searcher.calculateTreeBreakdown(r.assignment, false).total).toBe(r.score);
    }
  });
});
