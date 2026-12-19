/**
 * 2-tier Source.kt synchronization service:
 * - Tier 1 (Zero API rate limit, offline-safe): GitHub Pages bundled ./data/version.json + ./data/source.kt
 * - Tier 2 (Optional instant fetch): Direct raw.githubusercontent.com fetch with Source.kt validation & diff
 */

import { diffCharaData, parseCharaData, parseSourceKt } from "../engine/parser";
import type { SourceDiff } from "../engine/types";
import { CodedError } from "../i18n/codedError";
import type { StorageAdapter } from "../store/db";
import type { CachedSourceRecord } from "../store/schema";

export const SOURCE_REPO_OWNER = "mee1080";
export const SOURCE_REPO_NAME = "umaishow";
export const SOURCE_REPO_BRANCH = "main";
export const SOURCE_REPO_PATH =
  "core/src/commonMain/kotlin/io/github/mee1080/umaishow/data/Source.kt";

export const REMOTE_RAW_SOURCE_URL = `https://raw.githubusercontent.com/${SOURCE_REPO_OWNER}/${SOURCE_REPO_NAME}/${SOURCE_REPO_BRANCH}/${SOURCE_REPO_PATH}`;

export interface BundledVersionMeta {
  sha: string;
  updatedAt: string;
  source?: string;
}

export interface SyncOutcome {
  record: CachedSourceRecord;
  isUpdated: boolean;
  diff: SourceDiff;
  fromCache: boolean;
}

export async function computeContentHash(text: string): Promise<string> {
  if (typeof crypto !== "undefined" && crypto.subtle) {
    try {
      const data = new TextEncoder().encode(text);
      const digest = await crypto.subtle.digest("SHA-256", data);
      return Array.from(new Uint8Array(digest))
        .map((b) => b.toString(16).padStart(2, "0"))
        .join("");
    } catch {
      // Fallback below
    }
  }
  // Deterministic FNV-1a 64-bit hex fallback
  let h1 = 0x811c9dc5 >>> 0;
  let h2 = 0x9e3779b9 >>> 0;
  for (let i = 0; i < text.length; i++) {
    const c = text.charCodeAt(i);
    h1 = Math.imul(h1 ^ c, 0x01000193) >>> 0;
    h2 = Math.imul(h2 ^ (c + i), 0x85ebca6b) >>> 0;
  }
  return `${h1.toString(16).padStart(8, "0")}${h2.toString(16).padStart(8, "0")}`;
}

export type FetchLike = (input: string, init?: RequestInit) => Promise<Response>;

function isIsoTimestampNewer(candidate?: string, baseline?: string): boolean {
  if (!candidate || !baseline) return false;
  const tCand = Date.parse(candidate);
  const tBase = Date.parse(baseline);
  return Number.isFinite(tCand) && Number.isFinite(tBase) && tCand > tBase;
}

export class SourceSyncService {
  private readonly baseDataUrl: string;

  constructor(
    private readonly storage: StorageAdapter,
    private readonly fetchFn: FetchLike = (input, init) => fetch(input, init),
    baseDataUrl = "./data",
  ) {
    this.baseDataUrl = baseDataUrl.replace(/\/+$/, "") || "./data";
  }

  /**
   * Startup sync (Tier 1):
   * Uses bundled static data/version.json & data/source.kt (SW-cached),
   * gracefully falling back to IndexedDB cache when offline.
   */
  async loadInitialSource(): Promise<SyncOutcome> {
    let cached = await this.storage.loadCachedSource();
    if (cached) {
      try {
        parseSourceKt(cached.content);
      } catch {
        // Recover automatically from corrupted IndexedDB/localStorage cache
        await this.storage.clearCachedSource();
        cached = null;
      }
    }

    // Try reading bundled version metadata + source from our own origin / Service Worker
    let bundledMeta: BundledVersionMeta | null = null;
    try {
      const metaRes = await this.fetchFn(`${this.baseDataUrl}/version.json`, {
        cache: "no-cache",
      });
      if (metaRes.ok) {
        bundledMeta = (await metaRes.json()) as BundledVersionMeta;
      }
    } catch {
      // Offline or unreachable
    }

    // Fetch bundled source when cache is absent, when Tier-1 sha advanced, or when bundled
    // updatedAt is strictly newer than a previous raw-github/manual cache.
    const shouldFetchBundled =
      !cached ||
      (bundledMeta !== null &&
        bundledMeta.sha !== cached.sha &&
        ((cached.origin !== "raw-github" && cached.origin !== "manual-file") ||
          isIsoTimestampNewer(bundledMeta.updatedAt, cached.updatedAt)));

    if (!shouldFetchBundled && cached) {
      return {
        record: cached,
        isUpdated: false,
        diff: { addedCharacters: [], updatedCharacters: [] },
        fromCache: true,
      };
    }

    try {
      const srcRes = await this.fetchFn(`${this.baseDataUrl}/source.kt`, {
        cache: "no-cache",
      });
      if (!srcRes.ok) {
        throw new Error(`HTTP ${srcRes.status}`);
      }
      const content = await srcRes.text();
      parseSourceKt(content); // Validate integrity before saving

      const hash = bundledMeta?.sha || (await computeContentHash(content));
      const diff = cached
        ? diffCharaData(parseCharaData(cached.content), parseCharaData(content))
        : { addedCharacters: [], updatedCharacters: [] };
      const isUpdated = Boolean(
        cached &&
          (cached.content !== content ||
            diff.addedCharacters.length > 0 ||
            diff.updatedCharacters.length > 0),
      );

      const record: CachedSourceRecord = {
        content,
        sha: hash,
        updatedAt: bundledMeta?.updatedAt || new Date().toISOString(),
        origin: cached ? "pages" : "bundled",
      };
      await this.storage.saveCachedSource(record);

      return { record, isUpdated, diff, fromCache: false };
    } catch (err) {
      if (cached) {
        return {
          record: cached,
          isUpdated: false,
          diff: { addedCharacters: [], updatedCharacters: [] },
          fromCache: true,
        };
      }
      const detail = err instanceof Error ? err.message : String(err);
      throw new CodedError(
        "err.source.load_failed",
        { detail },
        `Source.kt の読み込みに失敗しました: ${detail}`,
      );
    }
  }

  /**
   * Manual instant update (Tier 2):
   * Directly fetches raw.githubusercontent.com (CORS-enabled, no GitHub API rate limit).
   */
  async fetchLatestFromGitHubRaw(
    currentContent?: string,
  ): Promise<SyncOutcome> {
    const cached = await this.storage.loadCachedSource();
    const prevContent = currentContent ?? cached?.content;

    const res = await this.fetchFn(REMOTE_RAW_SOURCE_URL, { cache: "no-store" });
    if (!res.ok) {
      throw new CodedError(
        "err.source.fetch_http",
        { status: res.status },
        `GitHub からの Source.kt 取得に失敗しました (HTTP ${res.status})`,
      );
    }
    const content = await res.text();
    // Throws if format is invalid
    parseSourceKt(content);

    const isUpdated = prevContent === undefined || prevContent !== content;
    if (!isUpdated) {
      const record: CachedSourceRecord = cached ?? {
        content,
        sha: await computeContentHash(content),
        updatedAt: new Date().toISOString(),
        origin: "raw-github",
      };
      return {
        record,
        isUpdated: false,
        diff: { addedCharacters: [], updatedCharacters: [] },
        fromCache: false,
      };
    }

    const hash = await computeContentHash(content);
    const diff = prevContent
      ? diffCharaData(parseCharaData(prevContent), parseCharaData(content))
      : { addedCharacters: [], updatedCharacters: [] };

    const record: CachedSourceRecord = {
      content,
      sha: hash,
      updatedAt: new Date().toISOString(),
      origin: "raw-github",
    };
    await this.storage.saveCachedSource(record);

    return { record, isUpdated: true, diff, fromCache: false };
  }

  /**
   * Manual local Source.kt import (for completely offline updates).
   */
  async importManualSource(
    content: string,
    currentContent?: string,
  ): Promise<SyncOutcome> {
    const cached = await this.storage.loadCachedSource();
    const prevContent = currentContent ?? cached?.content;

    parseSourceKt(content);
    const hash = await computeContentHash(content);
    const diff = prevContent
      ? diffCharaData(parseCharaData(prevContent), parseCharaData(content))
      : { addedCharacters: [], updatedCharacters: [] };
    const isUpdated = prevContent === undefined || prevContent !== content;

    const record: CachedSourceRecord = {
      content,
      sha: hash,
      updatedAt: new Date().toISOString(),
      origin: "manual-file",
    };
    await this.storage.saveCachedSource(record);

    return { record, isUpdated, diff, fromCache: false };
  }
}
