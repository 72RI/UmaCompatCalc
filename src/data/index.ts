/** Bundled master datasets (G1 races, race schedule, kana grouping). */

import characterIdsRaw from "./character-ids.json";
import defaultG1Raw from "./default-g1.json";
import presetProfilesRaw from "./preset-profiles.json";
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

export const PRESET_PROFILE_PREFIX = "preset:" as const;

export const PRESET_PROFILE_KEYS = [
  "turf_a",
  "dirt_a",
  "sprint_a",
  "mile_a",
  "medium_a",
  "long_a",
  "front_a",
  "pace_a",
  "late_a",
  "end_a",
] as const;

export type PresetProfileKey = (typeof PRESET_PROFILE_KEYS)[number];
export type PresetProfileId = `${typeof PRESET_PROFILE_PREFIX}${PresetProfileKey}`;
export type PresetProfileCategory = "surface" | "distance" | "style";

export interface PresetProfile {
  readonly id: PresetProfileId;
  readonly key: PresetProfileKey;
  readonly i18nKey: `preset.${PresetProfileKey}`;
  readonly category: PresetProfileCategory;
  readonly characters: readonly string[];
}

const PRESET_CATEGORY_BY_KEY: Record<PresetProfileKey, PresetProfileCategory> = {
  turf_a: "surface",
  dirt_a: "surface",
  sprint_a: "distance",
  mile_a: "distance",
  medium_a: "distance",
  long_a: "distance",
  front_a: "style",
  pace_a: "style",
  late_a: "style",
  end_a: "style",
};

const rawPresetMap = presetProfilesRaw as Record<PresetProfileKey, string[]>;

export const PRESET_PROFILES: readonly PresetProfile[] = PRESET_PROFILE_KEYS.map(
  (key) => ({
    id: `${PRESET_PROFILE_PREFIX}${key}` as PresetProfileId,
    key,
    i18nKey: `preset.${key}` as `preset.${PresetProfileKey}`,
    category: PRESET_CATEGORY_BY_KEY[key],
    characters: Object.freeze((rawPresetMap[key] ?? []).slice()),
  }),
);

export const PRESET_PROFILE_BY_ID: ReadonlyMap<string, PresetProfile> = new Map(
  PRESET_PROFILES.map((p) => [p.id, p]),
);

export function isPresetProfileId(id: string): boolean {
  return id.startsWith(PRESET_PROFILE_PREFIX);
}

export function getPresetProfile(id: string): PresetProfile | undefined {
  return PRESET_PROFILE_BY_ID.get(id);
}

export const GRADE_TAB_ORDER = [
  "ジュニア級",
  "クラシック級",
  "シニア級",
] as const;

export type GradeName = (typeof GRADE_TAB_ORDER)[number];

const RACE_GRADE_SUFFIX_PATTERN = /（(?:クラシック|シニア)級）$/;

export interface NormalizedG1RaceMeta {
  readonly baseName: string;
  readonly grades: readonly GradeName[];
}

/**
 * Unique normalized G1 race list derived from DEFAULT_RACE_SCHEDULE (Classic/Senior suffixes stripped),
 * preserving calendar/grade appearance order (Junior -> Classic -> Senior).
 */
export const NORMALIZED_G1_RACES: readonly NormalizedG1RaceMeta[] = (() => {
  const map = new Map<string, GradeName[]>();
  for (const grade of GRADE_TAB_ORDER) {
    const periods = DEFAULT_RACE_SCHEDULE[grade];
    if (!periods) continue;
    for (const races of Object.values(periods)) {
      for (const raw of races) {
        const base = raw.trim().replace(RACE_GRADE_SUFFIX_PATTERN, "");
        if (!base) continue;
        const existing = map.get(base);
        if (!existing) {
          map.set(base, [grade]);
        } else if (!existing.includes(grade)) {
          existing.push(grade);
        }
      }
    }
  }
  return Array.from(map.entries()).map(([baseName, grades]) => ({
    baseName,
    grades,
  }));
})();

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
