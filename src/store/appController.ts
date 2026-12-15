/**
 * Framework-agnostic application controller (Facade).
 * Owns EngineClient, StorageAdapter, ProfileService, G1RaceService, I18nService, and SourceSyncService.
 * Any frontend (minimal Svelte 5 UI or future full redesign) can bind cleanly via getSnapshot() + subscribe().
 */

import { CHARACTER_ID_LEDGER, DEFAULT_G1_RACES } from "../data";
import { EngineClient, type SearchResponse } from "../engine/workerClient";
import type {
  AssignmentTuple,
  G1RaceMap,
  ScoreBreakdown,
  SearchPuzzlePathOptions,
  SourceDiff,
} from "../engine/types";
import { CodedError, I18nService, type LocaleCode } from "../i18n";
import { SourceSyncService, type FetchLike, type SyncOutcome } from "../sync/sourceSync";
import { StorageAdapter, type PersistenceStatus } from "./db";
import { G1RaceService, type PeriodConflict, type RegistrationProgress } from "./g1Service";
import {
  decodeProfileShareCode,
  encodeProfileShareCode,
  exportBackupJson,
  importBackupJson,
  type ImportResult,
  type SharedProfilePayload,
} from "./portability";
import { ProfileService } from "./profileService";
import {
  countProfileNameChars,
  createDefaultUserStore,
  createId,
  MAX_PROFILE_NAME_LENGTH,
  type AppSettings,
  type SavedSearchQuery,
  type SlotDomainSpec,
  type ThemeMode,
  type UserProfile,
  type UserStoreV1,
} from "./schema";

export interface SourceMetaSnapshot {
  sha: string;
  updatedAt: string;
  origin: "bundled" | "pages" | "raw-github" | "manual-file";
  elementScoreCount: number;
}

export interface AppSnapshot {
  initialized: boolean;
  characters: string[];
  availableCharacters: string[];
  sourceMeta: SourceMetaSnapshot | null;
  persistence: PersistenceStatus;
  settings: AppSettings;
  profiles: UserProfile[];
  activeExcludeProfileId: string | null;
  g1RaceOverrides: Record<string, string[]>;
  effectiveG1Races: G1RaceMap;
  savedQueries: SavedSearchQuery[];
  locale: LocaleCode;
  version: number;
}

export interface BootstrapOutcome {
  syncOutcome: SyncOutcome;
  newCharactersSinceLastVisit: string[];
}

export interface BootstrapOptions {
  /** Explicit locale requested by the URL path (e.g. /ko/ -> "ko"). Overrides saved locale for this visit. */
  urlLocale?: LocaleCode | null;
}

export interface AppControllerOptions {
  storage?: StorageAdapter;
  engine?: EngineClient;
  fetchFn?: FetchLike;
  baseDataUrl?: string;
  initialLocale?: LocaleCode;
}

export class AppController {
  readonly storage: StorageAdapter;
  readonly engine: EngineClient;
  readonly i18n: I18nService;
  readonly syncService: SourceSyncService;
  readonly profileService: ProfileService;
  readonly g1Service: G1RaceService;

  private store: UserStoreV1 = createDefaultUserStore();
  private initialized = false;
  private characters: string[] = [];
  private availableCharacters: string[] = [];
  private sourceMeta: SourceMetaSnapshot | null = null;
  private currentSourceContent = "";
  private persistence: PersistenceStatus = { backend: "memory", persisted: null };
  private snapshotVersion = 0;
  private listeners = new Set<(snap: AppSnapshot) => void>();

  constructor(options: AppControllerOptions = {}) {
    this.storage = options.storage ?? new StorageAdapter();
    this.engine = options.engine ?? new EngineClient(true);
    this.i18n = new I18nService(options.initialLocale);
    this.syncService = new SourceSyncService(
      this.storage,
      options.fetchFn,
      options.baseDataUrl,
    );
    this.profileService = new ProfileService(() => this.store);
    this.g1Service = new G1RaceService(() => this.store, DEFAULT_G1_RACES);
  }

  subscribe(listener: (snap: AppSnapshot) => void): () => void {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  }

  getSnapshot(): AppSnapshot {
    return {
      initialized: this.initialized,
      characters: this.characters.slice(),
      availableCharacters: this.availableCharacters.slice(),
      sourceMeta: this.sourceMeta ? { ...this.sourceMeta } : null,
      persistence: { ...this.persistence },
      settings: {
        ...this.store.settings,
        lastKnownCharacters: this.store.settings.lastKnownCharacters.slice(),
      },
      profiles: this.profileService.listProfiles().map((p) => ({
        ...p,
        characters: p.characters.slice(),
      })),
      activeExcludeProfileId: this.store.activeExcludeProfileId,
      g1RaceOverrides: Object.fromEntries(
        Object.entries(this.store.g1RaceOverrides).map(([k, v]) => [k, v.slice()]),
      ),
      effectiveG1Races: this.g1Service.getEffectiveRaceMap(),
      savedQueries: this.store.savedQueries.slice(),
      locale: this.i18n.getLocale(),
      version: this.snapshotVersion,
    };
  }

  private emit(): void {
    this.snapshotVersion++;
    const snap = this.getSnapshot();
    for (const listener of this.listeners) {
      listener(snap);
    }
  }

  private async persistAndEmit(): Promise<void> {
    await this.storage.saveUserStore(this.store);
    this.emit();
  }

  async bootstrap(options: BootstrapOptions = {}): Promise<BootstrapOutcome> {
    this.persistence = await this.storage.init();
    this.store = await this.storage.loadUserStore();
    this.i18n.setLocale(options.urlLocale ?? this.store.settings.locale);

    const syncOutcome = await this.syncService.loadInitialSource();
    this.currentSourceContent = syncOutcome.record.content;

    const activeProfile = this.profileService.getActiveExcludeProfile();
    const initRes = await this.engine.init({
      sourceContent: syncOutcome.record.content,
      g1Races: this.g1Service.getEffectiveRaceMap(),
      useRaceBonus: this.store.settings.useRaceBonus,
      excluded: activeProfile ? activeProfile.characters : [],
      profileName: activeProfile ? activeProfile.name : null,
    });

    this.characters = initRes.characters;
    this.syncAvailableCharactersLocal();
    this.sourceMeta = {
      sha: syncOutcome.record.sha,
      updatedAt: syncOutcome.record.updatedAt,
      origin: syncOutcome.record.origin,
      elementScoreCount: initRes.elementScoreCount,
    };

    // Detect characters newly introduced since user's previous visit
    const prevKnown = new Set(this.store.settings.lastKnownCharacters);
    const newCharactersSinceLastVisit =
      prevKnown.size > 0
        ? this.characters.filter((c) => !prevKnown.has(c))
        : syncOutcome.diff.addedCharacters;

    if (
      this.store.settings.lastKnownSourceSha !== syncOutcome.record.sha ||
      this.store.settings.lastKnownCharacters.length !== this.characters.length
    ) {
      this.store.settings.lastKnownSourceSha = syncOutcome.record.sha;
      this.store.settings.lastKnownCharacters = this.characters.slice();
      await this.storage.saveUserStore(this.store);
    }

    this.initialized = true;
    this.emit();

    return { syncOutcome, newCharactersSinceLastVisit };
  }

  private syncAvailableCharactersLocal(): void {
    const active = this.profileService.getActiveExcludeProfile();
    if (!active || active.characters.length === 0) {
      this.availableCharacters = this.characters.slice();
      return;
    }
    const excludedSet = new Set(active.characters);
    this.availableCharacters = this.characters.filter((c) => !excludedSet.has(c));
  }

  private async syncExcludedToEngine(): Promise<void> {
    const active = this.profileService.getActiveExcludeProfile();
    this.availableCharacters = await this.engine.setExcluded(
      active ? active.characters : [],
      active ? active.name : null,
    );
  }

  // ==========================================================================
  // Search & Breakdown
  // ==========================================================================

  async search(options: SearchPuzzlePathOptions): Promise<SearchResponse> {
    return await this.engine.search(options);
  }

  async calculateBreakdown(
    assignment: AssignmentTuple,
    useRaceBonus?: boolean,
  ): Promise<ScoreBreakdown> {
    return await this.engine.breakdown(assignment, useRaceBonus);
  }

  async abortSearch(): Promise<void> {
    await this.engine.abortAndRestart();
  }

  // ==========================================================================
  // Source.kt Sync (Manual GitHub raw / Manual local file)
  // ==========================================================================

  private async applySourceOutcome(outcome: SyncOutcome): Promise<SyncOutcome> {
    this.currentSourceContent = outcome.record.content;
    const reloadRes = await this.engine.reloadSource(outcome.record.content);
    this.characters = reloadRes.characters;
    await this.syncExcludedToEngine();
    this.sourceMeta = {
      sha: outcome.record.sha,
      updatedAt: outcome.record.updatedAt,
      origin: outcome.record.origin,
      elementScoreCount: reloadRes.elementScoreCount,
    };
    this.store.settings.lastKnownSourceSha = outcome.record.sha;
    this.store.settings.lastKnownCharacters = this.characters.slice();
    await this.persistAndEmit();
    return outcome;
  }

  async syncFromGitHubRaw(): Promise<SyncOutcome> {
    const outcome = await this.syncService.fetchLatestFromGitHubRaw(
      this.currentSourceContent || undefined,
    );
    return await this.applySourceOutcome(outcome);
  }

  async importManualSourceText(content: string): Promise<SyncOutcome> {
    const outcome = await this.syncService.importManualSource(
      content,
      this.currentSourceContent || undefined,
    );
    return await this.applySourceOutcome(outcome);
  }

  // ==========================================================================
  // App Settings & Persistence
  // ==========================================================================

  async setLocale(locale: LocaleCode): Promise<void> {
    const resolved = this.i18n.setLocale(locale);
    this.store.settings.locale = resolved;
    await this.persistAndEmit();
  }

  async setTheme(theme: ThemeMode): Promise<void> {
    this.store.settings.theme = theme;
    await this.persistAndEmit();
  }

  async setUseRaceBonus(enabled: boolean): Promise<void> {
    this.store.settings.useRaceBonus = enabled;
    await this.engine.setUseRaceBonus(enabled);
    await this.persistAndEmit();
  }

  async setInstantSearch(enabled: boolean): Promise<void> {
    this.store.settings.instantSearch = enabled;
    await this.persistAndEmit();
  }

  async requestPersistentStorage(): Promise<boolean | null> {
    const persisted = await this.storage.requestPersistentStorage();
    this.persistence = { backend: this.storage.getBackend(), persisted };
    this.emit();
    return persisted;
  }

  // ==========================================================================
  // Profiles
  // ==========================================================================

  async createProfile(
    name: string,
    characters: Iterable<string> = [],
    note?: string,
  ): Promise<UserProfile> {
    const profile = this.profileService.createProfile(name, characters, note);
    await this.persistAndEmit();
    return profile;
  }

  async updateProfileCharacters(
    id: string,
    characters: Iterable<string>,
    note?: string,
  ): Promise<UserProfile> {
    const profile = this.profileService.updateProfileCharacters(id, characters, note);
    if (this.store.activeExcludeProfileId === id) {
      await this.syncExcludedToEngine();
    }
    await this.persistAndEmit();
    return profile;
  }

  async renameProfile(id: string, newName: string): Promise<UserProfile> {
    const profile = this.profileService.renameProfile(id, newName);
    if (this.store.activeExcludeProfileId === id) {
      await this.syncExcludedToEngine();
    }
    await this.persistAndEmit();
    return profile;
  }

  async duplicateProfile(id: string, newName?: string): Promise<UserProfile> {
    const profile = this.profileService.duplicateProfile(id, newName);
    await this.persistAndEmit();
    return profile;
  }

  async deleteProfile(id: string): Promise<boolean> {
    const wasActive = this.store.activeExcludeProfileId === id;
    const deleted = this.profileService.deleteProfile(id);
    if (deleted) {
      if (wasActive) {
        await this.syncExcludedToEngine();
      }
      await this.persistAndEmit();
    }
    return deleted;
  }

  async setActiveExcludeProfile(id: string | null): Promise<void> {
    this.profileService.setActiveExcludeProfile(id);
    await this.syncExcludedToEngine();
    await this.persistAndEmit();
  }

  async appendCharactersToProfile(
    id: string,
    characters: Iterable<string>,
    alsoActivate = false,
  ): Promise<{ profile: UserProfile; addedCount: number }> {
    const res = this.profileService.appendCharacters(id, characters);
    if (alsoActivate) {
      this.profileService.setActiveExcludeProfile(id);
    }
    if (this.store.activeExcludeProfileId === id) {
      await this.syncExcludedToEngine();
    }
    await this.persistAndEmit();
    return res;
  }

  resolveSlotDomain(spec: SlotDomainSpec): string[] {
    return this.profileService.resolveSlotDomain(spec, this.availableCharacters);
  }

  // ==========================================================================
  // G1 Races (Patch-based)
  // ==========================================================================

  async setCharacterG1Races(
    chara: string,
    races: Iterable<string>,
  ): Promise<{ isOverridden: boolean }> {
    const res = this.g1Service.setCharacterRaces(chara, races);
    await this.engine.setRaceMap(this.g1Service.getEffectiveRaceMap());
    await this.persistAndEmit();
    return res;
  }

  async resetCharacterG1Races(chara: string): Promise<boolean> {
    const changed = this.g1Service.resetCharacterRaces(chara);
    if (changed) {
      await this.engine.setRaceMap(this.g1Service.getEffectiveRaceMap());
      await this.persistAndEmit();
    }
    return changed;
  }

  async resetAllG1Overrides(): Promise<number> {
    const count = this.g1Service.resetAllOverrides();
    if (count > 0) {
      await this.engine.setRaceMap(this.g1Service.getEffectiveRaceMap());
      await this.persistAndEmit();
    }
    return count;
  }

  getG1RegistrationProgress(): RegistrationProgress {
    return this.g1Service.getRegistrationProgress(this.characters);
  }

  getSamePeriodRaces(raceName: string): readonly string[] {
    return this.g1Service.getSamePeriodRaces(raceName);
  }

  findG1PeriodConflicts(races: Iterable<string>): PeriodConflict[] {
    return this.g1Service.findPeriodConflicts(races);
  }

  exportEffectiveG1Json(): string {
    return this.g1Service.exportEffectiveJson();
  }

  // ==========================================================================
  // Saved Search Queries
  // ==========================================================================

  async saveSearchQuery(
    input: Omit<SavedSearchQuery, "id" | "updatedAt">,
  ): Promise<SavedSearchQuery> {
    const query: SavedSearchQuery = {
      ...input,
      id: createId(),
      updatedAt: new Date().toISOString(),
    };
    this.store.savedQueries = [query, ...this.store.savedQueries];
    await this.persistAndEmit();
    return query;
  }

  async deleteSearchQuery(id: string): Promise<boolean> {
    const before = this.store.savedQueries.length;
    this.store.savedQueries = this.store.savedQueries.filter((q) => q.id !== id);
    if (this.store.savedQueries.length !== before) {
      await this.persistAndEmit();
      return true;
    }
    return false;
  }

  // ==========================================================================
  // Portability (JSON Backup / Legacy settings.json / Compact Share Codes)
  // ==========================================================================

  exportBackup(): string {
    return exportBackupJson(this.store);
  }

  async importBackup(
    jsonText: string,
    mode: "replace" | "merge" = "merge",
  ): Promise<ImportResult> {
    const result = importBackupJson(jsonText, this.store, mode, DEFAULT_G1_RACES);
    this.store = result.store;
    this.i18n.setLocale(this.store.settings.locale);
    await this.engine.setUseRaceBonus(this.store.settings.useRaceBonus);
    await this.engine.setRaceMap(this.g1Service.getEffectiveRaceMap());
    await this.syncExcludedToEngine();
    await this.persistAndEmit();
    return result;
  }

  encodeProfileShareCode(profileId: string): string {
    const prof = this.profileService.getProfile(profileId);
    if (!prof) {
      throw new CodedError(
        "err.profile.not_found",
        undefined,
        `プロファイルが見つかりません: ${profileId}`,
      );
    }
    return encodeProfileShareCode(prof.characters, CHARACTER_ID_LEDGER);
  }

  encodeCharacterSelectionShareCode(characters: Iterable<string>): string {
    return encodeProfileShareCode(characters, CHARACTER_ID_LEDGER);
  }

  decodeProfileShareCode(code: string): SharedProfilePayload {
    return decodeProfileShareCode(code, CHARACTER_ID_LEDGER);
  }

  /**
   * Apply a decoded character-selection share code onto an existing profile.
   */
  async applyShareCodeToProfile(
    profileId: string,
    code: string,
  ): Promise<{ profile: UserProfile; unknownIdCount: number }> {
    const decoded = decodeProfileShareCode(code, CHARACTER_ID_LEDGER);
    const profile = await this.updateProfileCharacters(profileId, decoded.characters);
    return { profile, unknownIdCount: decoded.unknownIdCount };
  }

  /**
   * Import a character-selection share code as a newly created profile.
   */
  async importProfileShareCode(
    code: string,
    profileName?: string,
  ): Promise<{ profile: UserProfile; unknownIdCount: number }> {
    const decoded = decodeProfileShareCode(code, CHARACTER_ID_LEDGER);
    const defaultName = this.i18n.tr("profile.default_shared_name");
    const baseName = (profileName ?? "").trim() || defaultName;

    const fitWithSuffix = (base: string, suffix: string): string => {
      const maxBase = Math.max(
        1,
        MAX_PROFILE_NAME_LENGTH - countProfileNameChars(suffix),
      );
      return `${Array.from(base).slice(0, maxBase).join("").trim()}${suffix}`;
    };

    let targetName = Array.from(baseName).slice(0, MAX_PROFILE_NAME_LENGTH).join("").trim();
    let suffix = 2;
    while (this.profileService.findProfileByName(targetName)) {
      targetName = fitWithSuffix(baseName, ` (${suffix++})`);
    }
    const profile = await this.createProfile(targetName, decoded.characters);
    return { profile, unknownIdCount: decoded.unknownIdCount };
  }

  dispose(): void {
    this.engine.dispose();
    this.storage.close();
    this.listeners.clear();
  }
}

export type { SourceDiff };
