/** Bundled master datasets (G1 races, race schedule, kana grouping). */

import characterIdsRaw from "./character-ids.json";
import defaultG1Raw from "./default-g1.json";
import raceScheduleRaw from "./race-schedule.json";
import type { G1RaceMap, RaceSchedule } from "../engine/types";

/**
 * Append-only permanent character ID ledger for share codes.
 * Indices MUST NEVER be reordered or reused; retired entries become null.
 */
export const CHARACTER_ID_LEDGER: readonly (string | null)[] =
  characterIdsRaw as (string | null)[];

export const DEFAULT_G1_RACES: Readonly<G1RaceMap> = defaultG1Raw as G1RaceMap;
export const DEFAULT_RACE_SCHEDULE: Readonly<RaceSchedule> =
  raceScheduleRaw as RaceSchedule;

export const GRADE_TAB_ORDER = [
  "ジュニア級",
  "クラシック級",
  "シニア級",
] as const;

export type GradeName = (typeof GRADE_TAB_ORDER)[number];

export const KANA_ROWS: readonly (readonly [rowName: string, chars: string])[] = [
  ["ア行", "アイウエオァィゥェォヴあいうえおぁぃぅぇぉ"],
  ["カ行", "カキクケコガギグゲゴかきくけこがぎぐげご"],
  ["サ行", "サシスセソザジズゼゾさしすせそざじずぜぞ"],
  ["タ行", "タチツテトダヂヅデドッたちつてとだぢづでどっ"],
  ["ナ行", "ナニヌネノなにぬねの"],
  ["ハ行", "ハヒフヘホバビブベボパピプペポはひふへほばびぶべぼぱぴぷぺぽ"],
  ["マ行", "マミムメモまみむめも"],
  ["ヤ行", "ヤユヨャュョやゆよゃゅょ"],
  ["ラ行", "ラリルレロらりるれろ"],
  ["ワ行・他", "ワヰヱヲンわゐゑをん"],
];

const KANA_CHAR_TO_ROW = new Map<string, string>();
for (const [rowName, chars] of KANA_ROWS) {
  for (const ch of chars) {
    KANA_CHAR_TO_ROW.set(ch, rowName);
  }
}

/** O(1) lookup of Japanese 50-on kana row for character grouping. */
export function getKanaRow(name: string): string {
  if (!name) return "ワ行・他";
  return KANA_CHAR_TO_ROW.get(name[0]) ?? "ワ行・他";
}

export interface KanaGroup {
  rowName: string;
  characters: string[];
}

export function groupCharactersByKana(characters: readonly string[]): KanaGroup[] {
  const buckets = new Map<string, string[]>();
  for (const [rowName] of KANA_ROWS) {
    buckets.set(rowName, []);
  }
  for (const ch of characters) {
    const row = getKanaRow(ch);
    buckets.get(row)!.push(ch);
  }

  const groups: KanaGroup[] = [];
  for (const [rowName] of KANA_ROWS) {
    const list = buckets.get(rowName)!;
    if (list.length > 0) {
      list.sort((a, b) => (a < b ? -1 : a > b ? 1 : 0));
      groups.push({ rowName, characters: list });
    }
  }
  return groups;
}
