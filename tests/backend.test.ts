import "fake-indexeddb/auto";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import {
  CHARACTER_ID_LEDGER,
  DEFAULT_G1_RACES,
  getKanaRow,
  groupCharactersByKana,
  PRESET_PROFILE_KEYS,
  PRESET_PROFILES,
} from "../src/data";
import { EngineClient } from "../src/engine";
import { CodedError, I18nService } from "../src/i18n";
import {
  AppController,
  MAX_CUSTOM_CHARA_NAME_LENGTH,
  MAX_CUSTOM_RACE_NAME_LENGTH,
  MAX_PROFILE_NAME_LENGTH,
  SOURCE_SYNC_COOLDOWN_MS,
  StorageAdapter,
  decodeProfileShareCode,
  decodeSearchStateFromHash,
  encodeProfileShareCode,
  encodeSearchStateToHash,
  exportBackupJson,
  extractProfileShareCodeFromHash,
  importBackupJson,
  saveBackupViaFilePicker,
  type UserStoreV1,
} from "../src/store";
import { SourceSyncService, type FetchLike } from "../src/sync";

const sourceKt = readFileSync(resolve(process.cwd(), "public/data/source.kt"), "utf-8");

function makeMockFetch(
  overrides: Record<string, { status?: number; body: string }> = {},
): FetchLike {
  const routes: Record<string, { status?: number; body: string }> = {
    "./data/version.json": {
      body: JSON.stringify({ sha: "sha-v1", updatedAt: "2026-12-12T00:00:00Z" }),
    },
    "./data/source.kt": { body: sourceKt },
    ...overrides,
  };
  return async (input: string) => {
    const entry = routes[input];
    if (!entry) {
      return new Response("Not Found", { status: 404 });
    }
    return new Response(entry.body, { status: entry.status ?? 200 });
  };
}

describe("Backend Full Suite (IndexedDB, Profiles, G1 Patches, Portability, i18n, Sync)", () => {
  it("persists and reloads state cleanly via IndexedDB (fake-indexeddb)", async () => {
    const dbName = `test-db-${Date.now()}-${Math.random()}`;
    const storage1 = new StorageAdapter(dbName);
    const ctrl1 = new AppController({
      storage: storage1,
      engine: new EngineClient(false),
      fetchFn: makeMockFetch(),
    });

    await ctrl1.bootstrap();
    expect(ctrl1.getSnapshot().persistence.backend).toBe("indexeddb");
    const totalChars = ctrl1.getSnapshot().characters.length;
    expect(totalChars).toBeGreaterThanOrEqual(137);

    // Create profile, activate as global exclude, edit G1 override, switch locale
    const prof = await ctrl1.createProfile("未所持リスト", [
      "スペシャルウィーク",
      "トウカイテイオー",
    ]);
    await ctrl1.setActiveExcludeProfile(prof.id);
    await ctrl1.setUseRaceBonus(true);
    await ctrl1.setLocale("en");
    await ctrl1.setCharacterG1Races("スペシャルウィーク", ["日本ダービー", "天皇賞（春）"]);

    expect(ctrl1.getSnapshot().availableCharacters.length).toBe(totalChars - 2);
    expect(ctrl1.getSnapshot().availableCharacters).not.toContain("スペシャルウィーク");
    ctrl1.dispose();

    // Reopen the same IndexedDB database (simulating PWA offline restart!)
    const storage2 = new StorageAdapter(dbName);
    const offlineFetch: FetchLike = async () => {
      throw new Error("Offline");
    };
    const ctrl2 = new AppController({
      storage: storage2,
      engine: new EngineClient(false),
      fetchFn: offlineFetch,
    });

    const outcome = await ctrl2.bootstrap();
    expect(outcome.syncOutcome.fromCache).toBe(true);
    const snap2 = ctrl2.getSnapshot();
    expect(snap2.characters.length).toBe(totalChars);
    expect(snap2.availableCharacters.length).toBe(totalChars - 2);
    expect(snap2.settings.useRaceBonus).toBe(true);
    expect(snap2.locale).toBe("en");
    expect(snap2.g1RaceOverrides["スペシャルウィーク"]).toEqual([
      "天皇賞（春）",
      "日本ダービー",
    ]);

    // Verify search works offline with excluded characters applied
    const searchRes = await ctrl2.search({
      rootCharacter: "ホッコータルマエ",
      allowDuplicates: false,
      maxResults: 5,
      maxPerParent: 1,
      useRaceBonus: true,
    });
    expect(searchRes.results.length).toBe(5);
    for (const r of searchRes.results) {
      expect(r.assignment).not.toContain("スペシャルウィーク");
      expect(r.assignment).not.toContain("トウカイテイオー");
    }

    ctrl2.dispose();
  });

  it("handles Profile CRUD, inversion slot domains, and fallback default profile", async () => {
    const ctrl = new AppController({
      storage: new StorageAdapter(`test-prof-${Date.now()}-${Math.random()}`),
      engine: new EngineClient(false),
      fetchFn: makeMockFetch(),
    });
    await ctrl.bootstrap();
    const totalChars = ctrl.getSnapshot().characters.length;
    expect(totalChars).toBeGreaterThanOrEqual(137);

    const p1 = await ctrl.createProfile("ダート要因", [
      "オグリキャップ",
      "ホッコータルマエ",
      "スマートファルコン",
    ]);
    await ctrl.renameProfile(p1.id, "ダート因子");
    const dup = await ctrl.duplicateProfile(p1.id);
    expect(dup.name).toBe("ダート因子 (コピー)");
    expect(dup.characters).toEqual(p1.characters);

    // Slot domain resolution (normal and inverted)
    const normal = ctrl.resolveSlotDomain({
      type: "profile",
      profileId: p1.id,
      inverted: false,
    });
    expect(normal).toHaveLength(3);

    const inverted = ctrl.resolveSlotDomain({
      type: "profile",
      profileId: p1.id,
      inverted: true,
    });
    expect(inverted.length).toBe(totalChars - 3);
    expect(inverted).not.toContain("オグリキャップ");

    // Append characters (new character toast flow)
    const appRes = await ctrl.appendCharactersToProfile(
      p1.id,
      ["オグリキャップ", "エルコンドルパサー"],
      true,
    );
    expect(appRes.addedCount).toBe(1);
    expect(ctrl.getSnapshot().activeExcludeProfileId).toBe(p1.id);
    expect(ctrl.getSnapshot().availableCharacters.length).toBe(totalChars - 4);

    // Deleting all profiles restores default empty profile
    for (const p of ctrl.getSnapshot().profiles) {
      await ctrl.deleteProfile(p.id);
    }
    expect(ctrl.getSnapshot().profiles.length).toBe(1);
    expect(ctrl.getSnapshot().activeExcludeProfileId).toBeNull();
    ctrl.dispose();
  });

  it("manages G1 race overrides as clean patches and detects period conflicts", async () => {
    const ctrl = new AppController({
      storage: new StorageAdapter(`test-g1-${Date.now()}-${Math.random()}`),
      engine: new EngineClient(false),
      fetchFn: makeMockFetch(),
    });
    await ctrl.bootstrap();

    const target = "アーモンドアイ";
    const baseRaces = DEFAULT_G1_RACES[target];
    expect(baseRaces.length).toBeGreaterThan(0);

    // Modifying creates an override patch
    const res1 = await ctrl.setCharacterG1Races(target, ["日本ダービー"]);
    expect(res1.isOverridden).toBe(true);
    expect(ctrl.getSnapshot().g1RaceOverrides[target]).toEqual(["日本ダービー"]);

    // Setting back to identical base races automatically clears the patch!
    const res2 = await ctrl.setCharacterG1Races(target, baseRaces);
    expect(res2.isOverridden).toBe(false);
    expect(ctrl.getSnapshot().g1RaceOverrides[target]).toBeUndefined();

    // Simultaneous period conflict detection (e.g., 日本ダービー & オークス in クラシック級 5月後半)
    const conflicts = ctrl.findG1PeriodConflicts(["日本ダービー", "オークス", "皐月賞"]);
    expect(conflicts.length).toBe(1);
    expect(conflicts[0].grade).toBe("クラシック級");
    expect(conflicts[0].period).toBe("5月後半");
    expect(ctrl.getSamePeriodRaces("日本ダービー")).toContain("オークス");

    ctrl.dispose();
  });

  it("supports JSON backup/restore, rejects legacy desktop settings.json, and handles compact share codes", async () => {
    const ctrl = new AppController({
      storage: new StorageAdapter(`test-port-${Date.now()}-${Math.random()}`),
      engine: new EngineClient(false),
      fetchFn: makeMockFetch(),
    });
    await ctrl.bootstrap();
    const allChars = ctrl.getSnapshot().characters;

    // 1. Single-token versioned binary share code (selection-only, compact bitset!)
    const sampleChars = [allChars[0], allChars[15], allChars[77], allChars[allChars.length - 1]];
    const code = encodeProfileShareCode(sampleChars, CHARACTER_ID_LEDGER);
    expect(code).toMatch(/^UMA01[A-Za-z0-9_-]+$/);
    expect(code.includes(".")).toBe(false);
    const maxExpectedCodeLen =
      5 + Math.ceil(((4 + Math.ceil(CHARACTER_ID_LEDGER.length / 8) + 4) * 4) / 3);
    expect(code.length).toBeLessThanOrEqual(maxExpectedCodeLen);
    const decoded = decodeProfileShareCode(code, CHARACTER_ID_LEDGER);
    expect(decoded.version).toBe(1);
    expect(decoded.unknownIdCount).toBe(0);
    expect(decoded.characters.sort()).toEqual(sampleChars.slice().sort());
    expect(extractProfileShareCodeFromHash(`#p=${code}`)).toBe(code);

    // Empty selection roundtrip
    const emptyCode = encodeProfileShareCode([], CHARACTER_ID_LEDGER);
    expect(decodeProfileShareCode(emptyCode, CHARACTER_ID_LEDGER).characters).toEqual([]);

    // 2. URL hash search query roundtrip
    const hash = encodeSearchStateToHash({
      root: "ホッコータルマエ",
      fixed: { 2: "オグリキャップ" },
      allowDuplicates: false,
      maxPerParent: 2,
      maxResults: 20,
      useRaceBonus: true,
    });
    expect(decodeSearchStateFromHash(hash)).toEqual({
      root: "ホッコータルマエ",
      fixed: { 2: "オグリキャップ" },
      allowDuplicates: false,
      maxPerParent: 2,
      maxResults: 20,
      useRaceBonus: true,
    });

    // 3. Reject legacy Python desktop settings.json (removed)
    const legacySettingsJson = JSON.stringify({
      last_locale: "zh",
      use_race_bonus: true,
      active_exclude_profile: "旧デスクトップ未所持",
      profiles: {
        旧デスクトップ未所持: ["スペシャルウィーク", "サイレンススズカ"],
      },
      g1_race_overrides: {
        アグネスタキオン: ["日本ダービー", "皐月賞"],
      },
    });
    await expect(ctrl.importBackup(legacySettingsJson, "merge")).rejects.toSatisfy(
      (err: unknown) => err instanceof CodedError && err.code === "err.backup.unknown_schema",
    );

    // Prepare a G1 override for roundtrip check below
    await ctrl.setCharacterG1Races("アグネスタキオン", ["日本ダービー", "皐月賞"]);

    // 4. PWA JSON backup roundtrip (new umaffinity format + legacy umacompatcalc/umasearch compatibility)
    const exportedEnvelope = JSON.parse(ctrl.exportBackup()) as {
      format: string;
      version: number;
      exportedAt: string;
      data: UserStoreV1;
    };
    expect(exportedEnvelope.format).toBe("umaffinity-pwa-backup");

    const backupJson = exportBackupJson(exportedEnvelope.data);
    const reimport = importBackupJson(backupJson, exportedEnvelope.data, "replace");
    expect(reimport.sourceFormat).toBe("pwa-backup");
    expect(reimport.importedG1Overrides).toBe(1);

    for (const legacyFormat of ["umacompatcalc-pwa-backup", "umasearch-pwa-backup"]) {
      const legacyPwaBackupJson = JSON.stringify({
        ...exportedEnvelope,
        format: legacyFormat,
      });
      const reimportLegacyPwa = importBackupJson(
        legacyPwaBackupJson,
        exportedEnvelope.data,
        "replace",
      );
      expect(reimportLegacyPwa.sourceFormat).toBe("pwa-backup");
      expect(reimportLegacyPwa.importedG1Overrides).toBe(1);
    }

    ctrl.dispose();
  });

  it("detects new characters on Tier-2 raw GitHub / manual Source.kt sync", async () => {
    const modifiedSource = sourceKt.replace(
      'const val chara: String = """',
      'const val chara: String = """\n新実装ウマ娘:芝,中距離,逃げ',
    );
    const ctrl = new AppController({
      storage: new StorageAdapter(`test-sync-${Date.now()}-${Math.random()}`),
      engine: new EngineClient(false),
      fetchFn: makeMockFetch(),
    });
    await ctrl.bootstrap();
    const initialCount = ctrl.getSnapshot().characters.length;
    expect(initialCount).toBeGreaterThanOrEqual(137);

    const outcome = await ctrl.importManualSourceText(modifiedSource);
    expect(outcome.isUpdated).toBe(true);
    expect(outcome.diff.addedCharacters).toEqual(["新実装ウマ娘"]);
    expect(ctrl.getSnapshot().characters.length).toBe(initialCount + 1);
    expect(ctrl.getSnapshot().sourceMeta?.origin).toBe("manual-file");

    ctrl.dispose();
  });

  it("translates UI/data strings in ja/en/zh with fallback and groups kana rows", () => {
    const i18n = new I18nService("ja");
    expect(i18n.tr("search.submit")).toBe("探索");
    expect(i18n.tr("profile.saved_toast", { name: "未所持", count: 5 })).toBe(
      "プロファイル「未所持」(5人)を保存しました",
    );

    i18n.setLocale("en");
    expect(i18n.tr("search.submit")).toBe("Search");
    expect(i18n.trGrade("クラシック級")).toBe("Classic");
    expect(i18n.trKanaRow("カ行")).toBe("Ka-row");
    expect(i18n.tr("toast.no_results")).toBe("No valid combinations found.");

    i18n.setLocale("zh-TW");
    expect(i18n.trGrade("クラシック級")).toBe("經典級");
    i18n.setLocale("zh-CN");
    expect(i18n.trGrade("クラシック級")).toBe("经典级");
    i18n.setLocale("ko");
    expect(i18n.trGrade("クラシック級")).toBe("클래식급");
    i18n.setLocale("en");

    // External override takes highest priority
    i18n.setLocaleOverride("en", {
      chara: { スペシャルウィーク: "Special Week" },
    });
    expect(i18n.trChara("スペシャルウィーク")).toBe("Special Week");

    expect(getKanaRow("スペシャルウィーク")).toBe("サ行");
    expect(getKanaRow("ヴィブロス")).toBe("ア行");
    const groups = groupCharactersByKana([
      "オグリキャップ",
      "スペシャルウィーク",
      "サイレンススズカ",
    ]);
    expect(groups.map((g) => g.rowName)).toEqual(["ア行", "サ行"]);
  });

  it("strips reactive Proxy objects before Web Worker postMessage structuredClone", async () => {
    // Simulate a browser Worker whose postMessage enforces real structuredClone()
    const clonedMessages: unknown[] = [];
    class StructuredCloneMockWorker {
      onmessage: ((e: MessageEvent) => void) | null = null;
      onerror: ((e: ErrorEvent) => void) | null = null;
      postMessage(msg: unknown): void {
        // Throws DataCloneError if any Proxy remains anywhere in msg
        const cloned = structuredClone(msg) as { id: number; type: string };
        clonedMessages.push(cloned);
        queueMicrotask(() => {
          if (cloned.type === "search") {
            this.onmessage?.({
              data: { id: cloned.id, ok: true, type: "search", results: [], elapsedMs: 1 },
            } as MessageEvent);
          } else if (cloned.type === "breakdown") {
            this.onmessage?.({
              data: {
                id: cloned.id,
                ok: true,
                type: "breakdown",
                breakdown: {
                  total: 0,
                  baseCompat: 0,
                  raceBonusTotal: 0,
                  childParent1: 0,
                  childParent2: 0,
                  parent1Parent2: 0,
                  leftGrand1: 0,
                  leftGrand2: 0,
                  rightGrand3: 0,
                  rightGrand4: 0,
                  racePairs: [],
                },
              },
            } as MessageEvent);
          }
        });
      }
      terminate(): void {}
    }

    const origWorker = globalThis.Worker;
    (globalThis as unknown as { Worker: unknown }).Worker = StructuredCloneMockWorker;
    try {
      const client = new EngineClient(true);
      const proxiedFixed = new Proxy({ 2: "オグリキャップ" }, {});
      const proxiedDomain = new Proxy({ 4: new Proxy(["スペシャルウィーク"], {}) }, {});
      const res = await client.search({
        rootCharacter: "ホッコータルマエ",
        partialNodes: proxiedFixed,
        domainNodes: proxiedDomain,
        allowDuplicates: false,
      });
      expect(res.results).toEqual([]);

      const proxiedAssignment = new Proxy(
        ["a", "b", "c", "d", "e", "f", "g"] as [
          string,
          string,
          string,
          string,
          string,
          string,
          string,
        ],
        {},
      );
      const bd = await client.breakdown(proxiedAssignment, true);
      expect(bd.total).toBe(0);
      expect(clonedMessages.length).toBe(2);
      client.dispose();
    } finally {
      (globalThis as unknown as { Worker: unknown }).Worker = origWorker;
    }
  });

  it("maintains backward/forward share-code compatibility across character additions and blocks tampered/random strings", async () => {
    const ctrl = new AppController({
      storage: new StorageAdapter(`test-uma01-${Date.now()}-${Math.random()}`),
      engine: new EngineClient(false),
      fetchFn: makeMockFetch(),
    });
    await ctrl.bootstrap();

    // 1. Verify append-only ledger covers all characters in bundled Source.kt without duplicates
    const nonNullLedger = CHARACTER_ID_LEDGER.filter((v): v is string => v !== null);
    expect(new Set(nonNullLedger).size).toBe(nonNullLedger.length);
    for (const c of ctrl.getSnapshot().characters) {
      expect(nonNullLedger).toContain(c);
    }

    // 2. Backward compatibility: old ledger code decoded against expanded ledger (even with A-row new chars appended)
    const oldLedger = CHARACTER_ID_LEDGER.slice();
    const picked = ["アーモンドアイ", "スペシャルウィーク", "ホッコータルマエ", "ワンダーアキュート"];
    const oldCode = encodeProfileShareCode(picked, oldLedger);
    expect(oldCode.length).toBeLessThanOrEqual(40);

    const expandedLedger = [...oldLedger, "アアア新ウマ娘", "イ新ウマ娘"];
    const decodedInNew = decodeProfileShareCode(oldCode, expandedLedger);
    expect(decodedInNew.characters).toEqual(picked.slice().sort());
    expect(decodedInNew.unknownIdCount).toBe(0);

    // 3. Forward compatibility: new ledger code (including newly appended ID) decoded on older ledger
    const newCode = encodeProfileShareCode(
      ["アーモンドアイ", "ホッコータルマエ", "アアア新ウマ娘"],
      expandedLedger,
    );
    const decodedInOld = decodeProfileShareCode(newCode, oldLedger);
    expect(decodedInOld.characters).toEqual(["アーモンドアイ", "ホッコータルマエ"]);
    expect(decodedInOld.unknownIdCount).toBe(1);

    // 4. Extra-names fallback: characters fetched via manual GitHub raw before CI ledger update
    const extraCode = encodeProfileShareCode(
      ["ホッコータルマエ", "実装直後ウマ娘A", "実装直後ウマ娘B"],
      oldLedger,
    );
    const decodedExtra = decodeProfileShareCode(extraCode, oldLedger);
    expect(decodedExtra.characters).toEqual(
      ["ホッコータルマエ", "実装直後ウマ娘A", "実装直後ウマ娘B"].sort(),
    );
    expect(decodedExtra.unknownIdCount).toBe(0);

    // 5. Reject random, legacy, truncated, extended, or 1-char tampered codes
    const invalidInputs = [
      "",
      "random-garbage",
      "UMA1.YWJj.ZGVm",
      "UMA00AAAAAAAAAAAAAA",
      "UMA01",
      "UMA01notvalid!!!!",
      "UMA01randomstring1234567890",
      oldCode.slice(0, -1),
      `${oldCode}A`,
      // Future version prefix
      `UMA02${oldCode.slice(5)}`,
    ];
    for (const bad of invalidInputs) {
      expect(() => decodeProfileShareCode(bad, oldLedger), `reject: ${bad}`).toThrow();
    }

    // Future version produces helpful update message
    expect(() => decodeProfileShareCode(`UMA99${oldCode.slice(5)}`, oldLedger)).toThrow(
      /新しいバージョン \(v99\)/,
    );

    // Flip 1 character in payload -> CRC-32 / canonical Base64URL must reject
    const midIdx = Math.floor(oldCode.length / 2);
    const flippedChar = oldCode[midIdx] === "A" ? "B" : "A";
    const tampered = oldCode.slice(0, midIdx) + flippedChar + oldCode.slice(midIdx + 1);
    expect(() => decodeProfileShareCode(tampered, oldLedger)).toThrow();

    // 6. Deterministic share code & apply-to-existing vs import-as-new + 40-char profile name limit
    const jp40 = "あ".repeat(MAX_PROFILE_NAME_LENGTH);
    const en40 = "a".repeat(MAX_PROFILE_NAME_LENGTH);
    const jp41 = "あ".repeat(MAX_PROFILE_NAME_LENGTH + 1);
    const en41 = "a".repeat(MAX_PROFILE_NAME_LENGTH + 1);

    const p40 = await ctrl.createProfile(jp40, ["ホッコータルマエ"]);
    const pEn = await ctrl.createProfile(en40, ["ホッコータルマエ"]);
    expect(p40.name).toBe(jp40);
    // Identical selection produces identical share code regardless of profile name
    expect(ctrl.encodeProfileShareCode(p40.id)).toBe(ctrl.encodeProfileShareCode(pEn.id));

    // Apply share code directly onto existing profile (no duplicate profile created)
    const applyRes = await ctrl.applyShareCodeToProfile(pEn.id, oldCode);
    expect(applyRes.profile.name).toBe(en40);
    expect(applyRes.profile.characters).toEqual(picked.slice().sort());

    // Duplicating a 40-char profile safely truncates to fit within 40 chars
    const dup40 = await ctrl.duplicateProfile(p40.id);
    expect(Array.from(dup40.name).length).toBeLessThanOrEqual(MAX_PROFILE_NAME_LENGTH);

    // Importing as new with a 40-char colliding name stays <= 40 chars
    const { profile: imported40 } = await ctrl.importProfileShareCode(oldCode, jp40);
    expect(Array.from(imported40.name).length).toBeLessThanOrEqual(MAX_PROFILE_NAME_LENGTH);
    expect(imported40.characters).toEqual(picked.slice().sort());

    await expect(ctrl.createProfile(jp41)).rejects.toThrow(/40 文字以内/);
    await expect(ctrl.createProfile(en41)).rejects.toThrow(/40 文字以内/);
    await expect(ctrl.renameProfile(p40.id, jp41)).rejects.toThrow(/40 文字以内/);
    await expect(ctrl.createProfile("改行\n禁止")).rejects.toThrow(/制御文字/);

    ctrl.dispose();
  });

  it("applies URL locale on bootstrap without overwriting saved locale and resolves absolute baseDataUrl", async () => {
    const dbName = `test-url-locale-${Date.now()}-${Math.random()}`;
    const fetchedUrls: string[] = [];
    const trackingFetch: FetchLike = async (input: string) => {
      fetchedUrls.push(input);
      if (input === "/data/version.json") {
        return new Response(
          JSON.stringify({ sha: "sha-v1", updatedAt: "2026-12-16T00:00:00Z" }),
          { status: 200 },
        );
      }
      if (input === "/data/source.kt") {
        return new Response(sourceKt, { status: 200 });
      }
      return new Response("Not Found", { status: 404 });
    };

    // First visit: save "ja" in IndexedDB
    const ctrl1 = new AppController({
      storage: new StorageAdapter(dbName),
      engine: new EngineClient(false),
      fetchFn: trackingFetch,
      baseDataUrl: "/data/",
    });
    await ctrl1.bootstrap();
    await ctrl1.setLocale("ja");
    expect(fetchedUrls).toContain("/data/version.json");
    expect(fetchedUrls).toContain("/data/source.kt");
    ctrl1.dispose();

    // Second visit: open /ko/ -> displays Korean immediately without clobbering saved "ja"
    const ctrl2 = new AppController({
      storage: new StorageAdapter(dbName),
      engine: new EngineClient(false),
      fetchFn: trackingFetch,
      baseDataUrl: "/data",
      initialLocale: "ko",
    });
    await ctrl2.bootstrap({ urlLocale: "ko" });
    expect(ctrl2.getSnapshot().locale).toBe("ko");
    ctrl2.dispose();

    // Third visit: return to root / -> saved "ja" preference is still intact
    const ctrl3 = new AppController({
      storage: new StorageAdapter(dbName),
      engine: new EngineClient(false),
      fetchFn: trackingFetch,
      baseDataUrl: "/data",
    });
    await ctrl3.bootstrap({ urlLocale: null });
    expect(ctrl3.getSnapshot().locale).toBe("ja");
    ctrl3.dispose();
  });

  it("manages per-locale custom character names, untranslated exclusion union, toggle guards, and persistence", async () => {
    const dbName = `test-chara-i18n-${Date.now()}-${Math.random()}`;
    const ctrl = new AppController({
      storage: new StorageAdapter(dbName),
      engine: new EngineClient(false),
      fetchFn: makeMockFetch(),
    });
    await ctrl.bootstrap();
    await ctrl.setLocale("en");

    // 1. Source.kt-only visibility: characters only in locale JSON never appear in controller roster
    const allChars = ctrl.getSnapshot().characters;
    expect(allChars).not.toContain("ブラストワンピース");
    expect(allChars).not.toContain("サムソンビッグ");
    expect(allChars).toContain("デアリングタクト");

    // 2. Hidden options default OFF; excludeUntranslated cannot activate while its option toggle is OFF
    expect(ctrl.getSnapshot().settings.showExcludeUntranslatedOption).toBe(false);
    expect(ctrl.getSnapshot().settings.excludeUntranslated).toBe(false);
    expect(ctrl.getSnapshot().settings.showCharaNameEditorTab).toBe(false);
    await ctrl.setExcludeUntranslated(true);
    expect(ctrl.getSnapshot().settings.excludeUntranslated).toBe(false);
    expect(ctrl.getSnapshot().availableCharacters.length).toBe(allChars.length);

    // 3. Enable Toggle 1 + excludeUntranslated in en -> excludes bundled-null chars
    const enBundledCount = allChars.filter((c) => ctrl.i18n.hasBundledCharaTranslation(c, "en")).length;
    await ctrl.setShowExcludeUntranslatedOption(true);
    await ctrl.setExcludeUntranslated(true);
    expect(ctrl.getSnapshot().visibleCharacters.length).toBe(enBundledCount);
    expect(ctrl.getSnapshot().visibleCharacters).not.toContain("デアリングタクト");
    expect(ctrl.getSnapshot().availableCharacters.length).toBe(enBundledCount);
    expect(ctrl.getSnapshot().availableCharacters).not.toContain("デアリングタクト");

    // G1 progress scoped to visibleCharacters reflects the untranslated filter
    const filteredG1Progress = ctrl.getG1RegistrationProgress(
      ctrl.getSnapshot().visibleCharacters,
    );
    expect(filteredG1Progress.total).toBe(enBundledCount);
    for (const c of filteredG1Progress.unregistered) {
      expect(ctrl.i18n.isCharaTranslated(c, "en")).toBe(true);
    }

    // Search results must also exclude untranslated characters
    const searchEn = await ctrl.search({
      rootCharacter: "スペシャルウィーク",
      allowDuplicates: false,
      maxResults: 5,
      maxPerParent: 1,
      useRaceBonus: false,
    });
    expect(searchEn.results.length).toBe(5);
    for (const r of searchEn.results) {
      for (const member of r.assignment) {
        expect(ctrl.i18n.isCharaTranslated(member, "en")).toBe(true);
      }
    }

    // 4. Union with global exclusion profile (visibleCharacters stays unaffected by global exclude)
    const exclProf = await ctrl.createProfile("EN Exclude", ["スペシャルウィーク"]);
    await ctrl.setActiveExcludeProfile(exclProf.id);
    expect(ctrl.getSnapshot().visibleCharacters.length).toBe(enBundledCount);
    expect(ctrl.getSnapshot().visibleCharacters).toContain("スペシャルウィーク");
    expect(ctrl.getSnapshot().availableCharacters.length).toBe(enBundledCount - 1);
    expect(ctrl.getSnapshot().availableCharacters).not.toContain("スペシャルウィーク");

    // 5. User edits a null character -> treated as translated and immediately included in visible & availableCharacters
    const editRes = await ctrl.setCharaNameOverride("en", "デアリングタクト", "Daring Tact");
    expect(editRes).toEqual({ isOverridden: true, savedName: "Daring Tact" });
    expect(ctrl.i18n.trChara("デアリングタクト")).toBe("Daring Tact");
    expect(ctrl.i18n.isCharaTranslated("デアリングタクト", "en")).toBe(true);
    expect(ctrl.getSnapshot().visibleCharacters).toContain("デアリングタクト");
    expect(ctrl.getSnapshot().visibleCharacters.length).toBe(enBundledCount + 1);
    expect(ctrl.getSnapshot().availableCharacters).toContain("デアリングタクト");
    expect(ctrl.getSnapshot().availableCharacters.length).toBe(enBundledCount);

    // 6. Danger Zone override on existing character & clean removal when matching bundled official name
    await ctrl.setCharaNameOverride("en", "オグリキャップ", "Oguri Custom");
    expect(ctrl.i18n.trChara("オグリキャップ")).toBe("Oguri Custom");
    const cleanMatch = await ctrl.setCharaNameOverride("en", "オグリキャップ", "Oguri Cap");
    expect(cleanMatch).toEqual({ isOverridden: false, savedName: null });
    expect(ctrl.getSnapshot().charaNameOverrides.en?.["オグリキャップ"]).toBeUndefined();

    // Validation rejects control chars and >60 chars
    await expect(ctrl.setCharaNameOverride("en", "フリオーソ", "Bad\nName")).rejects.toThrow(/制御文字/);
    await expect(
      ctrl.setCharaNameOverride("en", "フリオーソ", "a".repeat(MAX_CUSTOM_CHARA_NAME_LENGTH + 1)),
    ).rejects.toThrow(/60 文字以内/);

    // 7. Switching locales dynamically re-syncs visibleCharacters & availableCharacters
    const koBundledCount = allChars.filter((c) => ctrl.i18n.hasBundledCharaTranslation(c, "ko")).length;
    await ctrl.setLocale("ko");
    expect(ctrl.getSnapshot().visibleCharacters.length).toBe(koBundledCount);
    expect(ctrl.getSnapshot().availableCharacters.length).toBe(koBundledCount - 1);

    await ctrl.setLocale("ja");
    expect(ctrl.getSnapshot().visibleCharacters.length).toBe(allChars.length);
    expect(ctrl.getSnapshot().availableCharacters.length).toBe(allChars.length - 1);

    await ctrl.setLocale("en");
    expect(ctrl.getSnapshot().visibleCharacters.length).toBe(enBundledCount + 1);
    expect(ctrl.getSnapshot().availableCharacters.length).toBe(enBundledCount);

    // 8. Cold restart from IndexedDB preserves custom names, toggles, and active engine exclusions
    await ctrl.setShowCharaNameEditorTab(true);
    const exportedJson = ctrl.exportBackup();
    ctrl.dispose();

    const ctrl2 = new AppController({
      storage: new StorageAdapter(dbName),
      engine: new EngineClient(false),
      fetchFn: makeMockFetch(),
    });
    await ctrl2.bootstrap();
    expect(ctrl2.getSnapshot().locale).toBe("en");
    expect(ctrl2.getSnapshot().settings.showExcludeUntranslatedOption).toBe(true);
    expect(ctrl2.getSnapshot().settings.excludeUntranslated).toBe(true);
    expect(ctrl2.getSnapshot().settings.showCharaNameEditorTab).toBe(true);
    expect(ctrl2.i18n.trChara("デアリングタクト")).toBe("Daring Tact");
    expect(ctrl2.getSnapshot().availableCharacters.length).toBe(enBundledCount);
    expect(ctrl2.getSnapshot().availableCharacters).toContain("デアリングタクト");
    expect(ctrl2.getSnapshot().availableCharacters).not.toContain("フリオーソ");

    // 9. Disabling Toggle 1 automatically turns off excludeUntranslated (prevents ghost exclusions)
    await ctrl2.setShowExcludeUntranslatedOption(false);
    expect(ctrl2.getSnapshot().settings.excludeUntranslated).toBe(false);
    expect(ctrl2.getSnapshot().availableCharacters.length).toBe(allChars.length - 1);
    // Custom character name remains preserved even when toggles are hidden
    expect(ctrl2.i18n.trChara("デアリングタクト")).toBe("Daring Tact");

    // 10. Backup import roundtrip restores charaNameOverrides and settings
    const resetCount = await ctrl2.resetLocaleCharaNameOverrides("en");
    expect(resetCount).toBe(1);
    expect(ctrl2.i18n.trChara("デアリングタクト")).toBe("デアリングタクト");

    await ctrl2.importBackup(exportedJson, "merge");
    expect(ctrl2.i18n.trChara("デアリングタクト")).toBe("Daring Tact");
    expect(ctrl2.getSnapshot().settings.showExcludeUntranslatedOption).toBe(true);
    expect(ctrl2.getSnapshot().settings.excludeUntranslated).toBe(true);
    expect(ctrl2.getSnapshot().availableCharacters.length).toBe(enBundledCount);

    ctrl2.dispose();
  });

  it("prevents merge ID collisions, blocks __proto__ injection, validates share URLs, and handles AbortError", async () => {
    const dbName = `test-audit-hardening-${Date.now()}-${Math.random()}`;
    const ctrl = new AppController({
      storage: new StorageAdapter(dbName),
      engine: new EngineClient(false),
      fetchFn: makeMockFetch(),
    });
    await ctrl.bootstrap();

    // 1. A-4: Rename "default-exclude" locally, then merge a backup that also has id "default-exclude" under another name
    const defaultProf = ctrl.getSnapshot().profiles.find((p) => p.id === "default-exclude")!;
    await ctrl.renameProfile(defaultProf.id, "マイ未所持リスト");
    await ctrl.updateProfileCharacters(defaultProf.id, ["オグリキャップ"]);

    const incomingBackup = JSON.stringify({
      format: "umaffinity-pwa-backup",
      version: 1,
      exportedAt: "2026-12-18T00:00:00Z",
      data: {
        schemaVersion: 1,
        updatedAt: "2026-12-18T00:00:00Z",
        settings: { locale: "ja", theme: "system", useRaceBonus: false, instantSearch: false },
        profiles: {
          "default-exclude": {
            id: "default-exclude",
            name: "未所持・除外デフォルト",
            characters: ["スペシャルウィーク"],
            updatedAt: "2026-12-18T00:00:00Z",
          },
        },
        activeExcludeProfileId: "default-exclude",
        g1RaceOverrides: {},
        charaNameOverrides: {},
        savedQueries: [],
      },
    });
    await ctrl.importBackup(incomingBackup, "merge");
    const mergedProfiles = ctrl.getSnapshot().profiles;
    expect(mergedProfiles.length).toBe(2);
    const localRenamed = mergedProfiles.find((p) => p.name === "マイ未所持リスト");
    const importedDefault = mergedProfiles.find((p) => p.name === "未所持・除外デフォルト");
    expect(localRenamed?.characters).toEqual(["オグリキャップ"]);
    expect(importedDefault?.characters).toEqual(["スペシャルウィーク"]);
    expect(localRenamed?.id).not.toBe(importedDefault?.id);
    expect(ctrl.getSnapshot().activeExcludeProfileId).toBe(importedDefault?.id);

    // 2. B-3: Crafted JSON with __proto__ keys must not mutate object prototypes
    const maliciousJson = `{
      "format": "umaffinity-pwa-backup",
      "version": 1,
      "exportedAt": "2026-12-18T00:00:00Z",
      "data": {
        "schemaVersion": 1,
        "updatedAt": "2026-12-18T00:00:00Z",
        "settings": { "locale": "ja", "theme": "system", "useRaceBonus": false, "instantSearch": false },
        "profiles": {
          "__proto__": { "id": "__proto__", "name": "evil", "characters": ["スペシャルウィーク"] },
          "safe-id": { "id": "safe-id", "name": "安全プロファイル", "characters": ["オグリキャップ"] }
        },
        "activeExcludeProfileId": null,
        "g1RaceOverrides": {
          "__proto__": ["日本ダービー"],
          "アグネスタキオン": ["皐月賞"]
        },
        "charaNameOverrides": {
          "en": {
            "__proto__": "Evil",
            "デアリングタクト": "Daring Tact"
          }
        },
        "savedQueries": []
      }
    }`;
    const safeImport = importBackupJson(maliciousJson, JSON.parse(ctrl.exportBackup()).data, "replace");
    expect(Object.getPrototypeOf(safeImport.store.profiles)).toBe(Object.prototype);
    expect(Object.getPrototypeOf(safeImport.store.g1RaceOverrides)).toBe(Object.prototype);
    expect(Object.getPrototypeOf(safeImport.store.charaNameOverrides.en)).toBe(Object.prototype);
    expect(Object.keys(safeImport.store.profiles)).toEqual(["safe-id"]);
    expect(Object.keys(safeImport.store.g1RaceOverrides)).toEqual(["アグネスタキオン"]);
    expect(Object.keys(safeImport.store.charaNameOverrides.en ?? {})).toEqual(["デアリングタクト"]);

    // 3. B-4: decodeSearchStateFromHash rejects invalid types/NaN and applyTransientUseRaceBonus does not overwrite IndexedDB
    const weirdPayload = btoa(
      unescape(
        encodeURIComponent(
          JSON.stringify({
            root: "ホッコータルマエ",
            fixed: { 2: "オグリキャップ", 99: "不正スロット", 3: 12345 },
            maxResults: "NaN",
            maxPerParent: -5,
            allowDuplicates: "yes",
            useRaceBonus: true,
          }),
        ),
      ),
    )
      .replace(/\+/g, "-")
      .replace(/\//g, "_")
      .replace(/=+$/, "");
    expect(decodeSearchStateFromHash(`#q=${weirdPayload}`)).toEqual({
      root: "ホッコータルマエ",
      fixed: { 2: "オグリキャップ" },
      useRaceBonus: true,
    });
    expect(decodeSearchStateFromHash("#q=W10")).toBeNull(); // JSON array []

    expect(ctrl.getSnapshot().settings.useRaceBonus).toBe(false);
    await ctrl.applyTransientUseRaceBonus(true);
    expect(ctrl.getSnapshot().effectiveUseRaceBonus).toBe(true);
    expect(ctrl.getSnapshot().settings.useRaceBonus).toBe(false);
    // Persisting another setting must NOT accidentally persist the transient URL useRaceBonus
    await ctrl.setTheme("dark");
    ctrl.dispose();

    const ctrlReopen = new AppController({
      storage: new StorageAdapter(dbName),
      engine: new EngineClient(false),
      fetchFn: makeMockFetch(),
    });
    await ctrlReopen.bootstrap();
    expect(ctrlReopen.getSnapshot().settings.theme).toBe("dark");
    expect(ctrlReopen.getSnapshot().settings.useRaceBonus).toBe(false);
    expect(ctrlReopen.getSnapshot().effectiveUseRaceBonus).toBe(false);
    ctrlReopen.dispose();

    // 4. B-2: saveBackupViaFilePicker returns false cleanly on AbortError
    const origWindow = (globalThis as { window?: unknown }).window;
    (globalThis as { window?: unknown }).window = {
      showSaveFilePicker: async () => {
        throw new DOMException("The user aborted a request.", "AbortError");
      },
    };
    try {
      const saved = await saveBackupViaFilePicker('{"ok":true}');
      expect(saved).toBe(false);
    } finally {
      if (origWindow === undefined) {
        delete (globalThis as { window?: unknown }).window;
      } else {
        (globalThis as { window?: unknown }).window = origWindow;
      }
    }
  });

  it("recovers automatically from corrupted Source.kt cache and upgrades raw-github cache when newer bundled release arrives", async () => {
    const dbName = `test-sync-recover-${Date.now()}-${Math.random()}`;
    const storage = new StorageAdapter(dbName);
    await storage.init();

    // 1. A-5: Corrupted cached source.kt -> auto-clears and falls back to bundled /data/source.kt
    await storage.saveCachedSource({
      content: "CORRUPTED_NOT_KOTLIN_SOURCE",
      sha: "bad-sha",
      updatedAt: "2026-12-18T00:00:00Z",
      origin: "bundled",
    });
    const sync1 = new SourceSyncService(storage, makeMockFetch(), "./data");
    const recovered = await sync1.loadInitialSource();
    expect(recovered.fromCache).toBe(false);
    expect(recovered.record.origin).toBe("bundled");
    expect(recovered.record.content).toBe(sourceKt);

    // 2. A-5: Manual raw-github sync is preserved against older bundled meta, but superseded when bundled updatedAt is newer
    const rawUpdatedSourceKt = `${sourceKt}\n// raw-github update\n`;
    const newerSourceKt = sourceKt.replace(
      'const val chara: String = """',
      'const val chara: String = """\n自動配信新ウマ娘:芝,中距離,先行',
    );
    const syncRaw = new SourceSyncService(
      storage,
      async () => new Response(rawUpdatedSourceKt, { status: 200 }),
      "./data",
    );
    const rawOutcome = await syncRaw.fetchLatestFromGitHubRaw(sourceKt);
    expect(rawOutcome.isUpdated).toBe(true);
    expect(rawOutcome.record.origin).toBe("raw-github");

    // Older bundled meta -> stays on raw-github cache
    const syncOlder = new SourceSyncService(
      storage,
      makeMockFetch({
        "./data/version.json": {
          body: JSON.stringify({ sha: "older-sha", updatedAt: "2020-01-01T00:00:00Z" }),
        },
      }),
      "./data",
    );
    const olderOutcome = await syncOlder.loadInitialSource();
    expect(olderOutcome.fromCache).toBe(true);
    expect(olderOutcome.record.origin).toBe("raw-github");

    // Newer bundled meta (strictly newer updatedAt + new sha) -> fetches and updates cleanly
    const syncNewer = new SourceSyncService(
      storage,
      makeMockFetch({
        "./data/version.json": {
          body: JSON.stringify({ sha: "newer-sha", updatedAt: "2099-01-01T00:00:00Z" }),
        },
        "./data/source.kt": { body: newerSourceKt },
      }),
      "./data",
    );
    const newerOutcome = await syncNewer.loadInitialSource();
    expect(newerOutcome.fromCache).toBe(false);
    expect(newerOutcome.isUpdated).toBe(true);
    expect(newerOutcome.record.origin).toBe("pages");
    expect(newerOutcome.diff.addedCharacters).toEqual(["自動配信新ウマ娘"]);

    storage.close();
  });

  it("manages per-locale user race name overrides, validation, __proto__ guard, and backup persistence", async () => {
    const dbName = `test-race-i18n-${Date.now()}-${Math.random()}`;
    const ctrl = new AppController({
      storage: new StorageAdapter(dbName),
      engine: new EngineClient(false),
      fetchFn: makeMockFetch(),
    });
    await ctrl.bootstrap();
    await ctrl.setLocale("en");

    expect(ctrl.getSnapshot().settings.showRaceNameEditorTab).toBe(false);
    expect(ctrl.getSnapshot().raceNameOverrides).toEqual({});

    await ctrl.setShowRaceNameEditorTab(true);
    expect(ctrl.getSnapshot().settings.showRaceNameEditorTab).toBe(true);

    // Passing a Classic-suffixed key normalizes to canonical base key "有馬記念"
    const res = await ctrl.setRaceNameOverride("en", "有馬記念（クラシック級）", "Arima Kinen");
    expect(res).toEqual({ isOverridden: true, savedName: "Arima Kinen" });
    expect(ctrl.getSnapshot().raceNameOverrides.en).toEqual({ 有馬記念: "Arima Kinen" });
    expect(ctrl.i18n.trRace("有馬記念")).toBe("Arima Kinen");
    expect(ctrl.i18n.trRace("有馬記念（シニア級）")).toBe("Arima Kinen (Senior)");

    // Validation rejects control chars and >60 chars
    await expect(ctrl.setRaceNameOverride("en", "皐月賞", "Bad\nRace")).rejects.toThrow(/制御文字/);
    await expect(
      ctrl.setRaceNameOverride("en", "皐月賞", "r".repeat(MAX_CUSTOM_RACE_NAME_LENGTH + 1)),
    ).rejects.toThrow(/60 文字以内/);

    // Backup export + cold IndexedDB restart preserves raceNameOverrides and toggle
    const exportedJson = ctrl.exportBackup();
    ctrl.dispose();

    const ctrl2 = new AppController({
      storage: new StorageAdapter(dbName),
      engine: new EngineClient(false),
      fetchFn: makeMockFetch(),
    });
    await ctrl2.bootstrap();
    expect(ctrl2.getSnapshot().settings.showRaceNameEditorTab).toBe(true);
    expect(ctrl2.i18n.trRace("有馬記念（クラシック級）")).toBe("Arima Kinen (Classic)");

    // Reset all race overrides for en, then restore via merge backup
    const cleared = await ctrl2.resetLocaleRaceNameOverrides("en");
    expect(cleared).toBe(1);
    expect(ctrl2.i18n.trRace("有馬記念")).toBe("有馬記念");

    await ctrl2.importBackup(exportedJson, "merge");
    expect(ctrl2.i18n.trRace("有馬記念（シニア級）")).toBe("Arima Kinen (Senior)");

    // __proto__ injection guard inside raceNameOverrides
    const maliciousRaceJson = `{
      "format": "umaffinity-pwa-backup",
      "version": 1,
      "exportedAt": "2026-12-19T00:00:00Z",
      "data": {
        "schemaVersion": 1,
        "updatedAt": "2026-12-19T00:00:00Z",
        "settings": { "locale": "en", "theme": "system", "useRaceBonus": false, "instantSearch": false },
        "profiles": {},
        "activeExcludeProfileId": null,
        "g1RaceOverrides": {},
        "charaNameOverrides": {},
        "raceNameOverrides": {
          "en": {
            "__proto__": "Evil",
            "日本ダービー": "Japanese Derby"
          }
        },
        "savedQueries": []
      }
    }`;
    const safeRes = importBackupJson(maliciousRaceJson, JSON.parse(ctrl2.exportBackup()).data, "replace");
    expect(Object.getPrototypeOf(safeRes.store.raceNameOverrides.en)).toBe(Object.prototype);
    expect(Object.keys(safeRes.store.raceNameOverrides.en ?? {})).toEqual(["日本ダービー"]);

    ctrl2.dispose();
  });

  it("enforces 60s cooldown, skips redundant reload on unchanged sync, and allows retry after error", async () => {
    let now = 1_000_000;
    let remoteCalls = 0;
    let remoteHandler: () => Promise<Response> = async () =>
      new Response(sourceKt, { status: 200 });

    const fetchFn: FetchLike = async (input: string) => {
      if (input.includes("raw.githubusercontent.com")) {
        remoteCalls++;
        return await remoteHandler();
      }
      if (input === "./data/version.json") {
        return new Response(
          JSON.stringify({ sha: "sha-v1", updatedAt: "2026-12-19T00:00:00Z" }),
          { status: 200 },
        );
      }
      if (input === "./data/source.kt") {
        return new Response(sourceKt, { status: 200 });
      }
      return new Response("Not Found", { status: 404 });
    };

    const ctrl = new AppController({
      storage: new StorageAdapter(`test-cooldown-${Date.now()}-${Math.random()}`),
      engine: new EngineClient(false),
      fetchFn,
      nowFn: () => now,
    });
    await ctrl.bootstrap();
    const versionBefore = ctrl.getSnapshot().version;
    expect(ctrl.getSnapshot().sourceMeta?.origin).toBe("bundled");

    // 1. Unchanged sync -> skips engine reload & cache overwrite, starts 60s cooldown
    const res1 = await ctrl.syncFromGitHubRaw();
    expect(res1.isUpdated).toBe(false);
    expect(remoteCalls).toBe(1);
    expect(ctrl.getSnapshot().version).toBe(versionBefore);
    expect(ctrl.getSnapshot().sourceMeta?.origin).toBe("bundled");
    expect(ctrl.getSourceSyncCooldownRemainingMs()).toBe(SOURCE_SYNC_COOLDOWN_MS);

    // 2. Calling again during cooldown throws err.source.cooldown without hitting network
    now += 5_000;
    await expect(ctrl.syncFromGitHubRaw()).rejects.toSatisfy(
      (err: unknown) =>
        err instanceof CodedError &&
        err.code === "err.source.cooldown" &&
        err.params?.seconds === 55,
    );
    expect(remoteCalls).toBe(1);

    // 3. After 60s, a network error does NOT lock out immediate retry
    now += 55_000;
    expect(ctrl.getSourceSyncCooldownRemainingMs()).toBe(0);
    remoteHandler = async () => new Response("Server Error", { status: 500 });
    await expect(ctrl.syncFromGitHubRaw()).rejects.toSatisfy(
      (err: unknown) => err instanceof CodedError && err.code === "err.source.fetch_http",
    );
    expect(remoteCalls).toBe(2);
    expect(ctrl.getSourceSyncCooldownRemainingMs()).toBe(0);

    // 4. In-flight guard blocks concurrent invocations while fetch is pending
    const modifiedSource = sourceKt.replace(
      'const val chara: String = """',
      'const val chara: String = """\nテスト新キャラ:101,201',
    );
    let releaseFetch!: () => void;
    let notifyFetchStarted!: () => void;
    const fetchStarted = new Promise<void>((r) => {
      notifyFetchStarted = r;
    });
    remoteHandler = () => {
      notifyFetchStarted();
      return new Promise<Response>((resolveRes) => {
        releaseFetch = () => resolveRes(new Response(modifiedSource, { status: 200 }));
      });
    };
    const pendingSync = ctrl.syncFromGitHubRaw();
    await expect(ctrl.syncFromGitHubRaw()).rejects.toSatisfy(
      (err: unknown) =>
        err instanceof CodedError && err.code === "err.source.sync_in_progress",
    );
    await fetchStarted;
    releaseFetch();
    const res2 = await pendingSync;
    expect(res2.isUpdated).toBe(true);
    expect(res2.diff.addedCharacters).toEqual(["テスト新キャラ"]);
    expect(ctrl.getSnapshot().sourceMeta?.origin).toBe("raw-github");
    expect(ctrl.getSourceSyncCooldownRemainingMs()).toBe(SOURCE_SYNC_COOLDOWN_MS);

    ctrl.dispose();
  });

  it("exposes 10 built-in aptitude A presets for slot domains, duplication, share codes, and guards user store", async () => {
    const ctrl = new AppController({
      storage: new StorageAdapter(`test-presets-${Date.now()}-${Math.random()}`),
      engine: new EngineClient(false),
      fetchFn: makeMockFetch(),
    });
    await ctrl.bootstrap();

    const snap = ctrl.getSnapshot();
    expect(snap.presetProfiles.map((p) => p.key)).toEqual([...PRESET_PROFILE_KEYS]);
    const turf = snap.presetProfiles.find((p) => p.id === "preset:turf_a")!;
    const dirt = snap.presetProfiles.find((p) => p.id === "preset:dirt_a")!;
    expect(turf.characters.length).toBe(128);
    expect(dirt.characters.length).toBe(13);
    // Dual-aptitude characters belong to both Turf A and Dirt A
    for (const dual of ["アグネスデジタル", "イナリワン", "ユキノビジン", "ヴィクトワールピサ"]) {
      expect(turf.characters).toContain(dual);
      expect(dirt.characters).toContain(dual);
    }

    // Slot domain resolution (normal & inverted) respects global exclude
    const dirtResolved = ctrl.resolveSlotDomain({
      type: "profile",
      profileId: "preset:dirt_a",
      inverted: false,
    });
    expect(dirtResolved.length).toBe(13);

    const excl = await ctrl.createProfile("除外テスト", ["ハルウララ"]);
    await ctrl.setActiveExcludeProfile(excl.id);
    const dirtAfterExclude = ctrl.resolveSlotDomain({
      type: "profile",
      profileId: "preset:dirt_a",
      inverted: false,
    });
    expect(dirtAfterExclude.length).toBe(12);
    expect(dirtAfterExclude).not.toContain("ハルウララ");

    const nonDirt = ctrl.resolveSlotDomain({
      type: "profile",
      profileId: "preset:dirt_a",
      inverted: true,
    });
    expect(nonDirt.length).toBe(ctrl.getSnapshot().availableCharacters.length - 12);

    // Localized display name switches with locale
    expect(ctrl.getProfileDisplayName("preset:long_a")).toBe("長距離A");
    await ctrl.setLocale("en");
    expect(ctrl.getProfileDisplayName("preset:long_a")).toBe("Long A");
    await ctrl.setLocale("ja");

    // Duplicating a preset creates an editable user profile with auto-dedup naming
    const clone1 = await ctrl.duplicateProfile("preset:dirt_a");
    expect(clone1.name).toBe("ダートA");
    expect(clone1.id.startsWith("preset:")).toBe(false);
    expect(clone1.characters).toEqual([...dirt.characters]);
    const clone2 = await ctrl.duplicateProfile("preset:dirt_a");
    expect(clone2.name).toBe("ダートA (2)");

    // Share code encoding works directly on preset IDs
    const presetCode = ctrl.encodeProfileShareCode("preset:dirt_a");
    const decoded = ctrl.decodeProfileShareCode(presetCode);
    expect(decoded.characters).toEqual([...dirt.characters]);

    // Tampered backup with preset:* IDs is stripped by normalizeUserStore
    const tamperedJson = JSON.stringify({
      format: "umaffinity-pwa-backup",
      version: 1,
      exportedAt: "2026-12-19T00:00:00Z",
      data: {
        schemaVersion: 1,
        updatedAt: "2026-12-19T00:00:00Z",
        settings: { locale: "ja", theme: "system", useRaceBonus: false, instantSearch: false },
        profiles: {
          "preset:turf_a": {
            id: "preset:turf_a",
            name: "Injected",
            characters: ["スペシャルウィーク"],
          },
          "user-1": {
            id: "user-1",
            name: "通常プロファイル",
            characters: ["オグリキャップ"],
          },
        },
        activeExcludeProfileId: "preset:turf_a",
        g1RaceOverrides: {},
        charaNameOverrides: {},
        raceNameOverrides: {},
        savedQueries: [],
      },
    });
    const safeImport = importBackupJson(
      tamperedJson,
      JSON.parse(ctrl.exportBackup()).data,
      "replace",
    );
    expect(Object.keys(safeImport.store.profiles)).toEqual(["user-1"]);
    expect(safeImport.store.activeExcludeProfileId).toBeNull();

    ctrl.dispose();
  });

  it("hides pre-registered preset characters until Source.kt includes them and auto-activates on sync", async () => {
    const pendingChar = "先行登録ダートウマ娘";
    const customPresets = PRESET_PROFILES.map((p) =>
      p.id === "preset:dirt_a"
        ? { ...p, characters: [...p.characters, pendingChar].sort() }
        : p,
    );

    const ctrl = new AppController({
      storage: new StorageAdapter(`test-preset-pending-${Date.now()}-${Math.random()}`),
      engine: new EngineClient(false),
      fetchFn: makeMockFetch(),
      presetProfiles: customPresets,
    });
    await ctrl.bootstrap();

    // 1. Before Source.kt includes pendingChar: completely hidden across snapshot, domain, duplicate, share code
    const dirtBefore = ctrl
      .getSnapshot()
      .presetProfiles.find((p) => p.id === "preset:dirt_a")!;
    expect(dirtBefore.characters.length).toBe(13);
    expect(dirtBefore.characters).not.toContain(pendingChar);

    expect(
      ctrl.resolveSlotDomain({ type: "profile", profileId: "preset:dirt_a", inverted: false }),
    ).not.toContain(pendingChar);

    const dupBefore = await ctrl.duplicateProfile("preset:dirt_a");
    expect(dupBefore.characters).not.toContain(pendingChar);

    const codeBefore = ctrl.encodeProfileShareCode("preset:dirt_a");
    expect(ctrl.decodeProfileShareCode(codeBefore).characters).not.toContain(pendingChar);

    // 2. As soon as Source.kt adds pendingChar, presets automatically activate it with no rebuild needed
    const updatedSource = sourceKt.replace(
      'const val chara: String = """',
      `const val chara: String = """\n${pendingChar}:101,201`,
    );
    await ctrl.importManualSourceText(updatedSource);

    const dirtAfter = ctrl
      .getSnapshot()
      .presetProfiles.find((p) => p.id === "preset:dirt_a")!;
    expect(dirtAfter.characters.length).toBe(14);
    expect(dirtAfter.characters).toContain(pendingChar);

    expect(
      ctrl.resolveSlotDomain({ type: "profile", profileId: "preset:dirt_a", inverted: false }),
    ).toContain(pendingChar);

    const dupAfter = await ctrl.duplicateProfile("preset:dirt_a");
    expect(dupAfter.characters).toContain(pendingChar);

    const codeAfter = ctrl.encodeProfileShareCode("preset:dirt_a");
    expect(ctrl.decodeProfileShareCode(codeAfter).characters).toContain(pendingChar);

    ctrl.dispose();
  });
});
