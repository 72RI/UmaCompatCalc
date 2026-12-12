/**
 * Data portability: JSON backup/restore, Legacy Python settings.json importer,
 * ultra-compact Base64URL Bitset profile share codes, URL hash query sharing,
 * and optional File System Access API local file backup.
 */

import { DEFAULT_G1_RACES } from "../data";
import { compareCodePoint } from "../engine/bitset";
import type { G1RaceMap, SlotNodeId } from "../engine/types";
import { isSupportedLocale } from "../i18n";
import {
  createId,
  CURRENT_SCHEMA_VERSION,
  normalizeUserStore,
  type UserProfile,
  type UserStoreV1,
} from "./schema";

export interface PwaBackupEnvelope {
  format: "umasearch-pwa-backup";
  version: 1;
  exportedAt: string;
  data: UserStoreV1;
}

export interface ImportResult {
  store: UserStoreV1;
  sourceFormat: "pwa-backup" | "legacy-desktop";
  importedProfiles: number;
  importedG1Overrides: number;
}

export interface SharedProfilePayload {
  name: string;
  characters: string[];
}

export interface ShareableSearchState {
  root: string;
  fixed?: Partial<Record<SlotNodeId, string>>;
  allowDuplicates?: boolean;
  maxPerParent?: number;
  maxResults?: number;
  useRaceBonus?: boolean;
}

// ============================================================================
// Base64URL helpers (UTF-8 & binary safe, works in Browser and Node)
// ============================================================================

function bytesToBase64Url(bytes: Uint8Array): string {
  let binary = "";
  for (let i = 0; i < bytes.length; i++) {
    binary += String.fromCharCode(bytes[i]);
  }
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function base64UrlToBytes(b64url: string): Uint8Array {
  const padded =
    b64url.replace(/-/g, "+").replace(/_/g, "/") +
    "=".repeat((4 - (b64url.length % 4)) % 4);
  const binary = atob(padded);
  const out = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) {
    out[i] = binary.charCodeAt(i);
  }
  return out;
}

const textEncoder = new TextEncoder();
const textDecoder = new TextDecoder();

// ============================================================================
// 1. JSON Backup / Restore + Legacy Python Desktop settings.json Importer
// ============================================================================

export function exportBackupJson(store: UserStoreV1): string {
  const envelope: PwaBackupEnvelope = {
    format: "umasearch-pwa-backup",
    version: 1,
    exportedAt: new Date().toISOString(),
    data: normalizeUserStore(store),
  };
  return JSON.stringify(envelope, null, 2) + "\n";
}

function isPwaEnvelope(obj: Record<string, unknown>): boolean {
  return obj.format === "umasearch-pwa-backup" && typeof obj.data === "object" && obj.data !== null;
}

function isRawUserStoreV1(obj: Record<string, unknown>): boolean {
  return obj.schemaVersion === CURRENT_SCHEMA_VERSION && typeof obj.settings === "object";
}

function cleanSorted(arr: unknown): string[] {
  if (!Array.isArray(arr)) return [];
  const s = new Set<string>();
  for (const item of arr) {
    if (typeof item === "string" && item.trim()) s.add(item.trim());
  }
  return Array.from(s).sort(compareCodePoint);
}

function arraysEqual(a: readonly string[], b: readonly string[]): boolean {
  if (a.length !== b.length) return false;
  for (let i = 0; i < a.length; i++) {
    if (a[i] !== b[i]) return false;
  }
  return true;
}

/**
 * Convert legacy Python UmaSearch `%LOCALAPPDATA%/UmaSearch/settings.json` into UserStoreV1.
 * Extracts only actual diffs from DEFAULT_G1_RACES for g1_race_overrides.
 */
export function convertLegacyDesktopSettings(
  raw: Record<string, unknown>,
  baseStore: UserStoreV1,
  baseG1: Readonly<G1RaceMap> = DEFAULT_G1_RACES,
): { store: UserStoreV1; importedProfiles: number; importedG1Overrides: number } {
  const nowIso = new Date().toISOString();
  const next = normalizeUserStore(baseStore);

  if (typeof raw.use_race_bonus === "boolean") {
    next.settings.useRaceBonus = raw.use_race_bonus;
  }
  if (isSupportedLocale(raw.last_locale)) {
    next.settings.locale = raw.last_locale;
  }

  let importedProfiles = 0;
  const nameToId = new Map<string, string>();
  for (const p of Object.values(next.profiles)) {
    nameToId.set(p.name, p.id);
  }

  if (raw.profiles && typeof raw.profiles === "object" && !Array.isArray(raw.profiles)) {
    for (const [profName, charList] of Object.entries(
      raw.profiles as Record<string, unknown>,
    )) {
      if (!Array.isArray(charList)) continue;
      const cleanName = profName.trim();
      if (!cleanName) continue;
      const existingId = nameToId.get(cleanName);
      const id = existingId ?? createId();
      next.profiles[id] = {
        id,
        name: cleanName,
        characters: cleanSorted(charList),
        updatedAt: nowIso,
      };
      nameToId.set(cleanName, id);
      importedProfiles++;
    }
  }

  if (typeof raw.active_exclude_profile === "string") {
    const matchedId = nameToId.get(raw.active_exclude_profile.trim());
    if (matchedId) {
      next.activeExcludeProfileId = matchedId;
    }
  } else if (raw.active_exclude_profile === null) {
    next.activeExcludeProfileId = null;
  }

  let importedG1Overrides = 0;
  if (
    raw.g1_race_overrides &&
    typeof raw.g1_race_overrides === "object" &&
    !Array.isArray(raw.g1_race_overrides)
  ) {
    for (const [chara, racesRaw] of Object.entries(
      raw.g1_race_overrides as Record<string, unknown>,
    )) {
      if (!Array.isArray(racesRaw)) continue;
      const cleanName = chara.trim();
      if (!cleanName) continue;
      const cleanRaces = cleanSorted(racesRaw);
      const base = baseG1[cleanName];
      if (base !== undefined && arraysEqual(cleanRaces, cleanSorted(base))) {
        // Matches default exactly: keep override store clean
        delete next.g1RaceOverrides[cleanName];
      } else {
        next.g1RaceOverrides[cleanName] = cleanRaces;
        importedG1Overrides++;
      }
    }
  }

  next.updatedAt = nowIso;
  return { store: next, importedProfiles, importedG1Overrides };
}

/**
 * Import JSON from either a PWA backup file or a legacy desktop settings.json.
 */
export function importBackupJson(
  jsonText: string,
  currentStore: UserStoreV1,
  mode: "replace" | "merge" = "merge",
  baseG1: Readonly<G1RaceMap> = DEFAULT_G1_RACES,
): ImportResult {
  let parsed: unknown;
  try {
    parsed = JSON.parse(jsonText);
  } catch (e) {
    throw new Error(
      `JSON の解析に失敗しました: ${e instanceof Error ? e.message : String(e)}`,
    );
  }

  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    throw new Error("不正なバックアップファイル形式です。");
  }

  const obj = parsed as Record<string, unknown>;

  if (isPwaEnvelope(obj) || isRawUserStoreV1(obj)) {
    const incomingRaw = isPwaEnvelope(obj) ? obj.data : obj;
    const incoming = normalizeUserStore(incomingRaw);

    if (mode === "replace") {
      return {
        store: incoming,
        sourceFormat: "pwa-backup",
        importedProfiles: Object.keys(incoming.profiles).length,
        importedG1Overrides: Object.keys(incoming.g1RaceOverrides).length,
      };
    }

    // Merge mode: preserve existing profiles/overrides and merge incoming by name/key
    const merged = normalizeUserStore(currentStore);
    const nameToExistingId = new Map<string, string>();
    for (const p of Object.values(merged.profiles)) {
      nameToExistingId.set(p.name, p.id);
    }

    let importedProfiles = 0;
    for (const incProfile of Object.values(incoming.profiles)) {
      const targetId = nameToExistingId.get(incProfile.name) ?? incProfile.id;
      const nextProf: UserProfile = { ...incProfile, id: targetId };
      merged.profiles[targetId] = nextProf;
      nameToExistingId.set(nextProf.name, targetId);
      importedProfiles++;
    }

    if (incoming.activeExcludeProfileId) {
      const incActive = incoming.profiles[incoming.activeExcludeProfileId];
      if (incActive) {
        const mappedId = nameToExistingId.get(incActive.name);
        if (mappedId) merged.activeExcludeProfileId = mappedId;
      }
    }

    let importedG1Overrides = 0;
    for (const [chara, races] of Object.entries(incoming.g1RaceOverrides)) {
      merged.g1RaceOverrides[chara] = races.slice();
      importedG1Overrides++;
    }

    merged.settings = {
      ...merged.settings,
      locale: incoming.settings.locale,
      theme: incoming.settings.theme,
      useRaceBonus: incoming.settings.useRaceBonus,
      instantSearch: incoming.settings.instantSearch,
    };
    merged.updatedAt = new Date().toISOString();

    return {
      store: merged,
      sourceFormat: "pwa-backup",
      importedProfiles,
      importedG1Overrides,
    };
  }

  // Fallback: detect legacy desktop settings.json
  const hasLegacyKeys =
    "profiles" in obj ||
    "g1_race_overrides" in obj ||
    "active_exclude_profile" in obj ||
    "use_race_bonus" in obj ||
    "last_locale" in obj;

  if (!hasLegacyKeys) {
    throw new Error("UmaSearch のバックアップまたは settings.json 形式ではありません。");
  }

  const base = mode === "replace" ? normalizeUserStore(null) : currentStore;
  const converted = convertLegacyDesktopSettings(obj, base, baseG1);
  return {
    ...converted,
    sourceFormat: "legacy-desktop",
  };
}

// ============================================================================
// 2. Ultra-Compact Profile Share Code (Bitset + Base64URL: 137 chars -> ~24 chars!)
// ============================================================================

const SHARE_CODE_PREFIX = "UMA1";

/**
 * Encode a profile's character checklist into a compact share code.
 * Uses code-point sorted roster order so 137 characters compress into 18 bytes (24 Base64URL chars).
 */
export function encodeProfileShareCode(
  profileName: string,
  selectedCharacters: Iterable<string>,
  allCharacters: readonly string[],
): string {
  const sortedRoster = allCharacters.slice().sort(compareCodePoint);
  const selectedSet = new Set(selectedCharacters);
  const byteLen = Math.ceil(sortedRoster.length / 8);
  const bytes = new Uint8Array(byteLen);

  for (let i = 0; i < sortedRoster.length; i++) {
    if (selectedSet.has(sortedRoster[i])) {
      bytes[i >>> 3] |= 1 << (i & 7);
    }
  }

  const nameB64 = bytesToBase64Url(textEncoder.encode(profileName.trim() || "Shared"));
  const bitsB64 = bytesToBase64Url(bytes);
  return `${SHARE_CODE_PREFIX}.${nameB64}.${bitsB64}`;
}

/**
 * Decode a compact UMA1 share code back into profile name and character list.
 */
export function decodeProfileShareCode(
  code: string,
  allCharacters: readonly string[],
): SharedProfilePayload {
  const trimmed = code.trim();
  const parts = trimmed.split(".");
  if (parts.length !== 3 || parts[0] !== SHARE_CODE_PREFIX) {
    throw new Error("共有コードの形式が正しくありません（UMA1.<name>.<bits>）。");
  }

  const name = textDecoder.decode(base64UrlToBytes(parts[1])).trim() || "Shared";
  const bytes = base64UrlToBytes(parts[2]);
  const sortedRoster = allCharacters.slice().sort(compareCodePoint);
  const characters: string[] = [];

  for (let i = 0; i < sortedRoster.length; i++) {
    const byteIdx = i >>> 3;
    if (byteIdx >= bytes.length) break;
    if ((bytes[byteIdx] & (1 << (i & 7))) !== 0) {
      characters.push(sortedRoster[i]);
    }
  }

  return { name, characters };
}

// ============================================================================
// 3. URL Hash Sharing (Search Query & Profile Import Links)
// ============================================================================

export function encodeSearchStateToHash(state: ShareableSearchState): string {
  const json = JSON.stringify(state);
  const encoded = bytesToBase64Url(textEncoder.encode(json));
  return `#q=${encoded}`;
}

export function decodeSearchStateFromHash(hash: string): ShareableSearchState | null {
  const clean = hash.startsWith("#") ? hash.slice(1) : hash;
  const params = new URLSearchParams(clean);
  const rawQ = params.get("q");
  if (!rawQ) return null;
  try {
    const decoded = textDecoder.decode(base64UrlToBytes(rawQ));
    const parsed = JSON.parse(decoded) as ShareableSearchState;
    if (!parsed || typeof parsed.root !== "string" || !parsed.root) {
      return null;
    }
    return parsed;
  } catch {
    return null;
  }
}

export function extractProfileShareCodeFromHash(hash: string): string | null {
  const clean = hash.startsWith("#") ? hash.slice(1) : hash;
  const params = new URLSearchParams(clean);
  const code = params.get("p");
  return code && code.startsWith(`${SHARE_CODE_PREFIX}.`) ? code : null;
}

// ============================================================================
// 4. Optional File System Access API (Chrome/Edge Desktop Local JSON Sync)
// ============================================================================

interface FileSystemWritableStreamLike {
  write(data: string): Promise<void>;
  close(): Promise<void>;
}

interface FileSystemFileHandleLike {
  getFile(): Promise<File>;
  createWritable(): Promise<FileSystemWritableStreamLike>;
}

interface WindowWithFS {
  showSaveFilePicker?: (opts?: unknown) => Promise<FileSystemFileHandleLike>;
  showOpenFilePicker?: (opts?: unknown) => Promise<FileSystemFileHandleLike[]>;
}

export function isFileSystemAccessSupported(): boolean {
  if (typeof window === "undefined") return false;
  const w = window as unknown as WindowWithFS;
  return (
    typeof w.showSaveFilePicker === "function" &&
    typeof w.showOpenFilePicker === "function"
  );
}

export async function saveBackupViaFilePicker(
  jsonText: string,
  suggestedName = "umasearch-backup.json",
): Promise<boolean> {
  if (typeof window === "undefined") return false;
  const w = window as unknown as WindowWithFS;
  if (typeof w.showSaveFilePicker === "function") {
    const handle = await w.showSaveFilePicker({
      suggestedName,
      types: [
        {
          description: "UmaSearch JSON Backup",
          accept: { "application/json": [".json"] },
        },
      ],
    });
    const writable = await handle.createWritable();
    await writable.write(jsonText);
    await writable.close();
    return true;
  }
  // Standard browser download fallback
  const blob = new Blob([jsonText], { type: "application/json;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = suggestedName;
  a.click();
  URL.revokeObjectURL(url);
  return true;
}

export async function loadBackupTextViaFilePicker(): Promise<string | null> {
  if (typeof window === "undefined") return null;
  const w = window as unknown as WindowWithFS;
  if (typeof w.showOpenFilePicker === "function") {
    const [handle] = await w.showOpenFilePicker({
      multiple: false,
      types: [
        {
          description: "UmaSearch JSON Backup / settings.json",
          accept: { "application/json": [".json"] },
        },
      ],
    });
    if (!handle) return null;
    const file = await handle.getFile();
    return await file.text();
  }
  return null;
}
