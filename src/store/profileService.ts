/** Character profile CRUD, global exclusion, and slot domain resolution. */

import { PRESET_PROFILE_BY_ID, type PresetProfile } from "../data";
import { compareCodePoint } from "../engine/bitset";
import { CodedError } from "../i18n";
import {
  countProfileNameChars,
  createId,
  DEFAULT_PROFILE_NAME,
  MAX_PROFILE_NAME_LENGTH,
  validateProfileName,
  type SlotDomainSpec,
  type UserProfile,
  type UserStoreV1,
} from "./schema";

function normalizeCharList(chars: Iterable<string>): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const raw of chars) {
    const s = raw.trim();
    if (s && !seen.has(s)) {
      seen.add(s);
      out.push(s);
    }
  }
  out.sort(compareCodePoint);
  return out;
}

export class ProfileService {
  constructor(
    private readonly getStore: () => UserStoreV1,
    private readonly presetProfilesById: ReadonlyMap<string, PresetProfile> = PRESET_PROFILE_BY_ID,
  ) {}

  listProfiles(): UserProfile[] {
    return Object.values(this.getStore().profiles);
  }

  getProfile(id: string): UserProfile | undefined {
    return this.getStore().profiles[id];
  }

  findProfileByName(name: string): UserProfile | undefined {
    const clean = name.trim();
    return Object.values(this.getStore().profiles).find((p) => p.name === clean);
  }

  getActiveExcludeProfile(): UserProfile | null {
    const store = this.getStore();
    if (!store.activeExcludeProfileId) return null;
    return store.profiles[store.activeExcludeProfileId] ?? null;
  }

  getActiveExcludedCharacters(): string[] {
    return this.getActiveExcludeProfile()?.characters.slice() ?? [];
  }

  createProfile(
    name: string,
    characters: Iterable<string> = [],
    note?: string,
  ): UserProfile {
    const cleanName = validateProfileName(name);
    if (this.findProfileByName(cleanName)) {
      throw new CodedError(
        "err.profile.duplicate",
        { name: cleanName },
        `プロファイル「${cleanName}」は既に存在します。`,
      );
    }

    const profile: UserProfile = {
      id: createId(),
      name: cleanName,
      characters: normalizeCharList(characters),
      note,
      updatedAt: new Date().toISOString(),
    };
    this.getStore().profiles[profile.id] = profile;
    return profile;
  }

  updateProfileCharacters(
    id: string,
    characters: Iterable<string>,
    note?: string,
  ): UserProfile {
    const existing = this.getStore().profiles[id];
    if (!existing) {
      throw new CodedError(
        "err.profile.not_found",
        undefined,
        `指定されたプロファイルが見つかりません: ${id}`,
      );
    }
    const updated: UserProfile = {
      ...existing,
      characters: normalizeCharList(characters),
      note: note !== undefined ? note : existing.note,
      updatedAt: new Date().toISOString(),
    };
    this.getStore().profiles[id] = updated;
    return updated;
  }

  renameProfile(id: string, newName: string): UserProfile {
    const cleanNew = validateProfileName(newName);
    const existing = this.getStore().profiles[id];
    if (!existing) {
      throw new CodedError(
        "err.profile.not_found",
        undefined,
        `指定されたプロファイルが見つかりません: ${id}`,
      );
    }
    if (existing.name === cleanNew) {
      return existing;
    }
    const dup = this.findProfileByName(cleanNew);
    if (dup && dup.id !== id) {
      throw new CodedError(
        "err.profile.duplicate",
        { name: cleanNew },
        `プロファイル「${cleanNew}」は既に存在します。`,
      );
    }
    const updated: UserProfile = {
      ...existing,
      name: cleanNew,
      updatedAt: new Date().toISOString(),
    };
    this.getStore().profiles[id] = updated;
    return updated;
  }

  duplicateProfile(id: string, newName?: string): UserProfile {
    const src = this.getStore().profiles[id];
    if (!src) {
      throw new CodedError(
        "err.profile.not_found",
        undefined,
        `指定されたプロファイルが見つかりません: ${id}`,
      );
    }
    if (newName !== undefined) {
      return this.createProfile(newName, src.characters, src.note);
    }

    const fitWithSuffix = (base: string, suffix: string): string => {
      const maxBase = Math.max(1, MAX_PROFILE_NAME_LENGTH - countProfileNameChars(suffix));
      const trimmedBase = Array.from(base).slice(0, maxBase).join("").trim();
      return `${trimmedBase}${suffix}`;
    };

    let targetName = fitWithSuffix(src.name, " (コピー)");
    let num = 2;
    while (this.findProfileByName(targetName)) {
      targetName = fitWithSuffix(src.name, ` (コピー ${num++})`);
    }
    return this.createProfile(targetName, src.characters, src.note);
  }

  deleteProfile(id: string): boolean {
    const store = this.getStore();
    if (!store.profiles[id]) return false;

    delete store.profiles[id];
    if (store.activeExcludeProfileId === id) {
      store.activeExcludeProfileId = null;
    }

    // Ensure at least one profile always exists (matches core/profile_data.py)
    if (Object.keys(store.profiles).length === 0) {
      const fallbackId = "default-exclude";
      store.profiles[fallbackId] = {
        id: fallbackId,
        name: DEFAULT_PROFILE_NAME,
        characters: [],
        updatedAt: new Date().toISOString(),
      };
    }
    return true;
  }

  setActiveExcludeProfile(id: string | null): void {
    const store = this.getStore();
    if (id !== null && !store.profiles[id]) {
      store.activeExcludeProfileId = null;
      return;
    }
    store.activeExcludeProfileId = id;
  }

  appendCharacters(
    id: string,
    characters: Iterable<string>,
  ): { profile: UserProfile; addedCount: number } {
    const existing = this.getStore().profiles[id];
    if (!existing) {
      throw new CodedError(
        "err.profile.not_found",
        undefined,
        `指定されたプロファイルが見つかりません: ${id}`,
      );
    }
    const merged = new Set(existing.characters);
    const before = merged.size;
    for (const raw of characters) {
      const s = raw.trim();
      if (s) merged.add(s);
    }
    const addedCount = merged.size - before;
    const profile = this.updateProfileCharacters(id, merged);
    return { profile, addedCount };
  }

  /**
   * Resolve a slot's domain specification into effective available characters.
   * Mirrors SlotSelectorDialog._get_profile_effective_chars().
   */
  resolveSlotDomain(
    spec: SlotDomainSpec,
    availableCharacters: readonly string[],
  ): string[] {
    if (spec.type === "custom") {
      const selectedSet = new Set(spec.characters);
      return availableCharacters.filter((c) => selectedSet.has(c));
    }
    const profile =
      this.getStore().profiles[spec.profileId] ??
      this.presetProfilesById.get(spec.profileId);
    if (!profile) return [];
    const profSet = new Set(profile.characters);
    if (spec.inverted) {
      return availableCharacters.filter((c) => !profSet.has(c));
    }
    return availableCharacters.filter((c) => profSet.has(c));
  }
}
