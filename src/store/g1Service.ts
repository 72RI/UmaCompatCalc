/** G1 race bonus database service using base defaults + user patch overrides. */

import { DEFAULT_G1_RACES, DEFAULT_RACE_SCHEDULE } from "../data";
import { compareCodePoint } from "../engine/bitset";
import type { G1RaceMap, RaceSchedule } from "../engine/types";
import type { UserStoreV1 } from "./schema";

function normalizeRaces(races: Iterable<string>): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const raw of races) {
    const s = raw.trim();
    if (s && !seen.has(s)) {
      seen.add(s);
      out.push(s);
    }
  }
  out.sort(compareCodePoint);
  return out;
}

function sortedArraysEqual(a: readonly string[], b: readonly string[]): boolean {
  if (a.length !== b.length) return false;
  for (let i = 0; i < a.length; i++) {
    if (a[i] !== b[i]) return false;
  }
  return true;
}

export interface RegistrationProgress {
  total: number;
  registeredCount: number;
  unregistered: string[];
}

export interface PeriodConflict {
  grade: string;
  period: string;
  races: string[];
}

export class G1RaceService {
  private readonly raceToGroup = new Map<
    string,
    { grade: string; period: string; siblings: readonly string[] }
  >();

  constructor(
    private readonly getStore: () => UserStoreV1,
    private readonly baseRaces: Readonly<G1RaceMap> = DEFAULT_G1_RACES,
    private readonly schedule: Readonly<RaceSchedule> = DEFAULT_RACE_SCHEDULE,
  ) {
    for (const [grade, periods] of Object.entries(this.schedule)) {
      for (const [period, races] of Object.entries(periods)) {
        for (const r of races) {
          this.raceToGroup.set(r, { grade, period, siblings: races });
        }
      }
    }
  }

  getSchedule(): Readonly<RaceSchedule> {
    return this.schedule;
  }

  getBaseRacesFor(chara: string): readonly string[] | undefined {
    return this.baseRaces[chara];
  }

  isOverridden(chara: string): boolean {
    return Object.prototype.hasOwnProperty.call(this.getStore().g1RaceOverrides, chara);
  }

  getOverriddenCharacters(): string[] {
    return Object.keys(this.getStore().g1RaceOverrides).sort(compareCodePoint);
  }

  getEffectiveRaces(chara: string): string[] {
    const overrides = this.getStore().g1RaceOverrides;
    if (Object.prototype.hasOwnProperty.call(overrides, chara)) {
      return overrides[chara].slice();
    }
    const base = this.baseRaces[chara];
    return base ? base.slice() : [];
  }

  isRegistered(chara: string): boolean {
    const overrides = this.getStore().g1RaceOverrides;
    return (
      Object.prototype.hasOwnProperty.call(overrides, chara) ||
      Object.prototype.hasOwnProperty.call(this.baseRaces, chara)
    );
  }

  /**
   * Build merged G1RaceMap (base defaults + user overrides) for CompatibilitySearcher.
   */
  getEffectiveRaceMap(): G1RaceMap {
    const merged: Record<string, readonly string[]> = {};
    for (const [chara, races] of Object.entries(this.baseRaces)) {
      merged[chara] = races;
    }
    for (const [chara, races] of Object.entries(this.getStore().g1RaceOverrides)) {
      merged[chara] = races;
    }
    return merged;
  }

  /**
   * Save user G1 races for a character.
   * Automatically removes the override patch if it matches base defaults.
   */
  setCharacterRaces(chara: string, races: Iterable<string>): { isOverridden: boolean } {
    const clean = normalizeRaces(races);
    const overrides = this.getStore().g1RaceOverrides;
    const base = this.baseRaces[chara];

    if (base !== undefined) {
      const baseSorted = normalizeRaces(base);
      if (sortedArraysEqual(clean, baseSorted)) {
        delete overrides[chara];
        return { isOverridden: false };
      }
    }

    overrides[chara] = clean;
    return { isOverridden: true };
  }

  resetCharacterRaces(chara: string): boolean {
    const overrides = this.getStore().g1RaceOverrides;
    if (!Object.prototype.hasOwnProperty.call(overrides, chara)) {
      return false;
    }
    delete overrides[chara];
    return true;
  }

  resetAllOverrides(): number {
    const overrides = this.getStore().g1RaceOverrides;
    const count = Object.keys(overrides).length;
    this.getStore().g1RaceOverrides = {};
    return count;
  }

  getRegistrationProgress(allCharacters: readonly string[]): RegistrationProgress {
    const unregistered: string[] = [];
    for (const c of allCharacters) {
      if (!this.isRegistered(c)) {
        unregistered.push(c);
      }
    }
    return {
      total: allCharacters.length,
      registeredCount: allCharacters.length - unregistered.length,
      unregistered,
    };
  }

  /**
   * Return races held in the exact same grade & period (mutually exclusive in game).
   */
  getSamePeriodRaces(raceName: string): readonly string[] {
    return this.raceToGroup.get(raceName)?.siblings ?? [raceName];
  }

  /**
   * Validate that no two selected races share the same grade & period.
   */
  findPeriodConflicts(races: Iterable<string>): PeriodConflict[] {
    const bySlot = new Map<string, { grade: string; period: string; races: string[] }>();
    for (const r of races) {
      const info = this.raceToGroup.get(r);
      if (!info) continue;
      const key = `${info.grade}::${info.period}`;
      let entry = bySlot.get(key);
      if (!entry) {
        entry = { grade: info.grade, period: info.period, races: [] };
        bySlot.set(key, entry);
      }
      entry.races.push(r);
    }

    const conflicts: PeriodConflict[] = [];
    for (const entry of bySlot.values()) {
      if (entry.races.length > 1) {
        conflicts.push(entry);
      }
    }
    return conflicts;
  }

  /**
   * Export full G1 races map as formatted JSON (useful for updating base default-g1.json).
   */
  exportEffectiveJson(): string {
    const effective = this.getEffectiveRaceMap();
    const sorted: Record<string, string[]> = {};
    for (const key of Object.keys(effective).sort(compareCodePoint)) {
      sorted[key] = normalizeRaces(effective[key]);
    }
    return JSON.stringify(sorted, null, 2) + "\n";
  }
}
