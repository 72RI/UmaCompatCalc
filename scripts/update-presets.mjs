/**
 * Maintenance CLI for built-in Aptitude A preset profiles (src/data/preset-profiles.json).
 *
 * Game status-screen order (10 characters: Surface 2 + Distance 4 + Style 4):
 *   1: turf_a   (芝)
 *   2: dirt_a   (ダート)
 *   3: sprint_a (短距離)
 *   4: mile_a   (マイル)
 *   5: medium_a (中距離)
 *   6: long_a   (長距離)
 *   7: front_a  (逃げ)
 *   8: pace_a   (先行)
 *   9: late_a   (差し)
 *  10: end_a    (追込)
 *
 * Usage:
 *   npm run preset:update -- --check
 *   npm run preset:update -- --show "キャラ名"
 *   npm run preset:update -- "キャラ名" AG GCAB DAAG
 *   npm run preset:update -- "キャラ名" AGGCABDAAG
 *   npm run preset:update -- "キャラ名" 芝 中距離 先行 差し
 *   npm run preset:update -- --add "キャラ名" ダート
 *   npm run preset:update -- --remove "キャラ名" マイル
 *   npm run preset:update -- --pending "未反映新キャラ" AG GCAB DAAG
 *   npm run preset:update -- --rename "旧表記" "Source.kt正式名"
 *   npm run preset:update -- --interactive
 */

import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { createInterface } from "node:readline/promises";
import { stdin as input, stdout as output } from "node:process";

const SOURCE_PATH = resolve(process.cwd(), "public/data/source.kt");
const PRESETS_PATH = resolve(process.cwd(), "src/data/preset-profiles.json");
const OFFICIAL_DICT_PATH = resolve(process.cwd(), "src/i18n/locales/en.json");
const CHARA_PATTERN = /const\s+val\s+chara\s*:\s*String\s*=\s*"""([\s\S]*?)"""/;
const CONTROL_CHAR_PATTERN = /[\u0000-\u001F\u007F]/;

const PRESET_DEFS = [
  {
    key: "turf_a",
    label: "芝A",
    category: "surface",
    aliases: ["芝", "芝a", "turf", "turf_a"],
  },
  {
    key: "dirt_a",
    label: "ダートA",
    category: "surface",
    aliases: ["ダート", "ダートa", "ダ", "dirt", "dirt_a"],
  },
  {
    key: "sprint_a",
    label: "短距離A",
    category: "distance",
    aliases: ["短距離", "短距離a", "短", "sprint", "sprint_a"],
  },
  {
    key: "mile_a",
    label: "マイルA",
    category: "distance",
    aliases: ["マイル", "マイルa", "マ", "mile", "mile_a"],
  },
  {
    key: "medium_a",
    label: "中距離A",
    category: "distance",
    aliases: ["中距離", "中距離a", "中", "medium", "medium_a"],
  },
  {
    key: "long_a",
    label: "長距離A",
    category: "distance",
    aliases: ["長距離", "長距離a", "長", "long", "long_a"],
  },
  {
    key: "front_a",
    label: "逃げA",
    category: "style",
    aliases: ["逃げ", "逃げa", "逃", "front", "front_a"],
  },
  {
    key: "pace_a",
    label: "先行A",
    category: "style",
    aliases: ["先行", "先行a", "先", "pace", "pace_a"],
  },
  {
    key: "late_a",
    label: "差しA",
    category: "style",
    aliases: ["差し", "差しa", "差", "late", "late_a"],
  },
  {
    key: "end_a",
    label: "追込A",
    category: "style",
    aliases: ["追込", "追込a", "追", "end", "end_a"],
  },
];

const LABEL_BY_KEY = new Map(PRESET_DEFS.map((d) => [d.key, d.label]));
const ALIAS_TO_KEY = new Map();
for (const def of PRESET_DEFS) {
  for (const alias of def.aliases) {
    ALIAS_TO_KEY.set(alias.toLowerCase(), def.key);
  }
}

const VALID_RANK_PATTERN = /^[A-GSa-gs]{10}$/;

function compareCodePoint(a, b) {
  return a < b ? -1 : a > b ? 1 : 0;
}

function parseSourceCharacters() {
  const sourceText = readFileSync(SOURCE_PATH, "utf-8");
  const match = CHARA_PATTERN.exec(sourceText);
  if (!match) {
    throw new Error("Could not find 'const val chara' block in public/data/source.kt");
  }
  const names = [];
  const seen = new Set();
  for (const rawLine of match[1].trim().split(/\r?\n/)) {
    const line = rawLine.trim();
    const colonIdx = line.indexOf(":");
    if (colonIdx === -1) continue;
    const name = line.slice(0, colonIdx).trim();
    if (name && !seen.has(name)) {
      seen.add(name);
      names.push(name);
    }
  }
  names.sort(compareCodePoint);
  return names;
}

function loadOfficialCharaDict() {
  if (!existsSync(OFFICIAL_DICT_PATH)) return new Set();
  try {
    const parsed = JSON.parse(readFileSync(OFFICIAL_DICT_PATH, "utf-8"));
    const charaMap = parsed?.data?.chara;
    if (!charaMap || typeof charaMap !== "object") return new Set();
    return new Set(Object.keys(charaMap).map((k) => k.trim()).filter(Boolean));
  } catch {
    return new Set();
  }
}

function validateCharaName(raw) {
  const clean = (raw ?? "").trim();
  if (!clean) {
    throw new Error("キャラ名が空です。");
  }
  if (CONTROL_CHAR_PATTERN.test(clean)) {
    throw new Error("キャラ名に制御文字は使用できません。");
  }
  return clean;
}

function loadPresets() {
  if (!existsSync(PRESETS_PATH)) {
    throw new Error(`Preset file not found: ${PRESETS_PATH}`);
  }
  const raw = JSON.parse(readFileSync(PRESETS_PATH, "utf-8"));
  const normalized = {};
  for (const def of PRESET_DEFS) {
    const arr = Array.isArray(raw[def.key]) ? raw[def.key] : [];
    const set = new Set(arr.filter((v) => typeof v === "string" && v.trim()).map((v) => v.trim()));
    normalized[def.key] = Array.from(set).sort(compareCodePoint);
  }
  return normalized;
}

function savePresets(presets) {
  const ordered = {};
  for (const def of PRESET_DEFS) {
    const set = new Set(presets[def.key] ?? []);
    ordered[def.key] = Array.from(set).sort(compareCodePoint);
  }
  writeFileSync(PRESETS_PATH, JSON.stringify(ordered, null, 2) + "\n", "utf-8");
}

function getCharacterPresets(presets, chara) {
  return PRESET_DEFS.filter((d) => presets[d.key].includes(chara)).map((d) => d.key);
}

/**
 * Parse either:
 * - 10-char rank sequence (e.g. ["AG", "GCAB", "DAAG"] or ["AGGCABDAAG"])
 * - Explicit aptitude name tokens (e.g. ["芝", "中距離", "先行", "差し"])
 */
function parseAptitudeArgs(tokens) {
  if (tokens.length === 0) {
    throw new Error("適性引数が指定されていません。");
  }

  // First check if tokens join to a 10-character aptitude rank string (A-G / S)
  const joined = tokens.join("").replace(/[\s,/_-]+/g, "");
  const looksLikeRankTokens = tokens.every((t) => /^[A-GSa-gs,/_-]+$/.test(t));
  if (looksLikeRankTokens) {
    if (!VALID_RANK_PATTERN.test(joined)) {
      throw new Error(
        `ランク指定は 馬場2 + 距離4 + 脚質4 の計 10 文字（A〜G）で入力してください（入力: "${joined}" / ${joined.length}文字）。`,
      );
    }
    const keys = [];
    const upper = joined.toUpperCase();
    for (let i = 0; i < PRESET_DEFS.length; i++) {
      if (upper[i] === "A" || upper[i] === "S") {
        keys.push(PRESET_DEFS[i].key);
      }
    }
    return { mode: "ranks", keys };
  }

  // Otherwise parse explicit aptitude names (supports comma/space separation)
  const expanded = tokens
    .flatMap((t) => t.split(/[,、/]+/))
    .map((t) => t.trim())
    .filter(Boolean);
  const keys = [];
  const seen = new Set();
  for (const tok of expanded) {
    const mapped = ALIAS_TO_KEY.get(tok.toLowerCase());
    if (!mapped) {
      throw new Error(
        `未知の適性指定です: "${tok}"（利用可能: 芝, ダート, 短距離, マイル, 中距離, 長距離, 逃げ, 先行, 差し, 追込 または 10文字ランク）`,
      );
    }
    if (!seen.has(mapped)) {
      seen.add(mapped);
      keys.push(mapped);
    }
  }
  return { mode: "names", keys };
}

function applyCharacterUpdate(presets, chara, targetKeys, opMode) {
  const before = new Set(getCharacterPresets(presets, chara));
  const targetSet = new Set(targetKeys);
  const added = [];
  const removed = [];

  for (const def of PRESET_DEFS) {
    const set = new Set(presets[def.key]);
    const had = set.has(chara);
    let shouldHave = had;

    if (opMode === "set") {
      shouldHave = targetSet.has(def.key);
    } else if (opMode === "add") {
      shouldHave = had || targetSet.has(def.key);
    } else if (opMode === "remove") {
      shouldHave = had && !targetSet.has(def.key);
    }

    if (shouldHave && !had) {
      set.add(chara);
      added.push(def.key);
    } else if (!shouldHave && had) {
      set.delete(chara);
      removed.push(def.key);
    }
    presets[def.key] = Array.from(set).sort(compareCodePoint);
  }

  const after = getCharacterPresets(presets, chara);
  return { before: Array.from(before), after, added, removed };
}

function renameCharacterAcrossPresets(presets, oldName, newName) {
  const affected = [];
  for (const def of PRESET_DEFS) {
    const set = new Set(presets[def.key]);
    if (set.has(oldName)) {
      set.delete(oldName);
      set.add(newName);
      presets[def.key] = Array.from(set).sort(compareCodePoint);
      affected.push(def.key);
    }
  }
  return affected;
}

function findIncompleteCharacters(sourceChars, presets) {
  const byCategory = {
    surface: PRESET_DEFS.filter((d) => d.category === "surface").map((d) => d.key),
    distance: PRESET_DEFS.filter((d) => d.category === "distance").map((d) => d.key),
    style: PRESET_DEFS.filter((d) => d.category === "style").map((d) => d.key),
  };

  const incomplete = [];
  for (const chara of sourceChars) {
    const missing = [];
    if (!byCategory.surface.some((k) => presets[k].includes(chara))) missing.push("馬場");
    if (!byCategory.distance.some((k) => presets[k].includes(chara))) missing.push("距離");
    if (!byCategory.style.some((k) => presets[k].includes(chara))) missing.push("脚質");
    if (missing.length > 0) {
      incomplete.push({ chara, missing });
    }
  }

  const sourceSet = new Set(sourceChars);
  const pendingSet = new Set();
  for (const def of PRESET_DEFS) {
    for (const chara of presets[def.key]) {
      if (!sourceSet.has(chara)) pendingSet.add(chara);
    }
  }
  const pending = Array.from(pendingSet)
    .sort(compareCodePoint)
    .map((chara) => ({ chara, keys: getCharacterPresets(presets, chara) }));

  return { incomplete, pending };
}

function printHelp() {
  console.log(`UmaCompatCalc 適性Aプリセット更新ツール (src/data/preset-profiles.json)

ランク10文字の並び順（ゲーム内ステータス画面準拠: 馬場2 → 距離4 → 脚質4）:
  [芝, ダート] [短距離, マイル, 中距離, 長距離] [逃げ, 先行, 差し, 追込]

使い方:
  npm run preset:update -- --check
      source.kt 内の未登録・カテゴリ欠損キャラ、および先行登録済み（Source.kt待機中）キャラを表示します。

  npm run preset:update -- --show "キャラ名"
      指定キャラの現在の登録適性を表示します。

  npm run preset:update -- "キャラ名" AG GCAB DAAG
  npm run preset:update -- "キャラ名" AGGCABDAAG
      10文字の適性ランクから A の位置を抽出し、該当プリセットを上書き同期します。

  npm run preset:update -- "キャラ名" 芝 中距離 先行 差し
      適性名を直接列挙して上書き同期します。

  npm run preset:update -- --pending "未反映新キャラ" AG GCAB DAAG
      Source.kt 更新より先に新キャラの適性を先行登録します（Source.kt 反映後に自動有効化されます）。
      ※4言語公式キャラ名辞書に登録済みのキャラ名は --pending なしでも先行登録できます。

  npm run preset:update -- --add "キャラ名" ダート
      既存の登録を残したまま、衣装違い等で増えた適性Aを追記します（10文字ランクも可）。

  npm run preset:update -- --remove "キャラ名" マイル
      指定した適性プリセットからキャラを除外します（--all で全プリセットから除外）。

  npm run preset:update -- --rename "旧表記" "Source.kt正式名"
      先行登録時の表記ゆれ等を全 10 プリセット一括でリネーム修正します。

  npm run preset:update -- --interactive
      未登録キャラを 1 人ずつ対話入力で順次登録します。

オプション:
  --pending   Source.kt に未収録のキャラ名を先行登録許可（--force は互換エイリアス）
  --dry-run   ファイルを書き換えずに変更内容のみ確認
  -h, --help  このヘルプを表示`);
}

function printDiffSummary(chara, res, dryRun) {
  const prefix = dryRun ? "[dry-run] " : "";
  const addedStr = res.added.map((k) => `+${LABEL_BY_KEY.get(k)}`).join(" ");
  const removedStr = res.removed.map((k) => `-${LABEL_BY_KEY.get(k)}`).join(" ");
  const diffParts = [addedStr, removedStr].filter(Boolean).join(" / ") || "(変更なし)";
  const afterLabels = res.after.map((k) => LABEL_BY_KEY.get(k)).join(", ") || "(なし)";
  console.log(`${prefix}${chara}: ${diffParts}`);
  console.log(`  現在の適性A: ${afterLabels}`);
}

async function runInteractive(sourceChars, presets, dryRun) {
  const { incomplete } = findIncompleteCharacters(sourceChars, presets);
  if (incomplete.length === 0) {
    console.log(`全 ${sourceChars.length} キャラの馬場・距離・脚質プリセットが登録済みです。`);
    return;
  }
  console.log(`未登録・カテゴリ欠損キャラ: ${incomplete.length} 名`);
  console.log("順: 馬場2(芝ダ) 距離4(短マ中長) 脚質4(逃先差追) 例: AG GCAB DAAG");
  console.log("空Enterでスキップ / q で終了\n");

  const rl = createInterface({ input, output });
  let updatedCount = 0;
  try {
    for (let i = 0; i < incomplete.length; i++) {
      const { chara, missing } = incomplete[i];
      while (true) {
        const answer = (
          await rl.question(`[${i + 1}/${incomplete.length}] ${chara} (未設定: ${missing.join("/")}) > `)
        ).trim();
        if (!answer) {
          console.log("  -> スキップ");
          break;
        }
        if (answer.toLowerCase() === "q" || answer.toLowerCase() === "quit") {
          console.log("終了します。");
          return;
        }
        try {
          const parsed = parseAptitudeArgs(answer.split(/\s+/));
          const res = applyCharacterUpdate(presets, chara, parsed.keys, "set");
          if (!dryRun && (res.added.length > 0 || res.removed.length > 0)) {
            savePresets(presets);
          }
          if (res.added.length > 0 || res.removed.length > 0) updatedCount++;
          printDiffSummary(chara, res, dryRun);
          break;
        } catch (err) {
          console.error(`  エラー: ${err instanceof Error ? err.message : String(err)}`);
        }
      }
    }
  } finally {
    rl.close();
  }
  console.log(`\n完了: ${updatedCount} 名を更新しました${dryRun ? " (dry-run)" : ""}。`);
}

async function main() {
  const rawArgs = process.argv.slice(2);
  let dryRun = false;
  let allowPending = false;
  let opMode = "set";
  let checkOnly = false;
  let interactive = false;
  let showOnly = false;
  let renameMode = false;
  let removeAll = false;
  const positional = [];

  for (const arg of rawArgs) {
    if (arg === "-h" || arg === "--help") {
      printHelp();
      return;
    }
    if (arg === "--dry-run") {
      dryRun = true;
    } else if (arg === "--pending" || arg === "--force") {
      allowPending = true;
    } else if (arg === "--check") {
      checkOnly = true;
    } else if (arg === "-i" || arg === "--interactive") {
      interactive = true;
    } else if (arg === "--show") {
      showOnly = true;
    } else if (arg === "--rename") {
      renameMode = true;
    } else if (arg === "--add") {
      opMode = "add";
    } else if (arg === "--remove") {
      opMode = "remove";
    } else if (arg === "--all") {
      removeAll = true;
    } else if (arg.startsWith("-")) {
      throw new Error(`不明なオプションです: ${arg}`);
    } else {
      positional.push(arg);
    }
  }

  const sourceChars = parseSourceCharacters();
  const sourceSet = new Set(sourceChars);
  const officialDictSet = loadOfficialCharaDict();
  const presets = loadPresets();

  if (interactive) {
    await runInteractive(sourceChars, presets, dryRun);
    return;
  }

  if (checkOnly || (positional.length === 0 && !showOnly && !renameMode)) {
    const { incomplete, pending } = findIncompleteCharacters(sourceChars, presets);
    console.log(`Source.kt 収録キャラ数: ${sourceChars.length}`);
    for (const def of PRESET_DEFS) {
      const activeCount = presets[def.key].filter((c) => sourceSet.has(c)).length;
      const pendingCount = presets[def.key].length - activeCount;
      const suffix = pendingCount > 0 ? ` (うち先行登録 ${pendingCount} 名)` : "";
      console.log(`  ${def.label.padEnd(6, " ")} (${def.key}): ${activeCount} 名${suffix}`);
    }
    if (incomplete.length === 0) {
      console.log("\n未登録・カテゴリ欠損キャラはありません。");
    } else {
      console.log(`\n未登録・カテゴリ欠損キャラ (${incomplete.length} 名):`);
      for (const item of incomplete) {
        console.log(`  - ${item.chara} (欠損: ${item.missing.join(", ")})`);
      }
    }
    if (pending.length > 0) {
      console.log(`\n先行登録済み（Source.kt 待機中: ${pending.length} 名）:`);
      for (const item of pending) {
        const labels = item.keys.map((k) => LABEL_BY_KEY.get(k)).join(", ");
        console.log(`  - ${item.chara}: ${labels}`);
      }
      console.log('  ※ Source.kt 反映後に表記ゆれで残った場合は --rename "<旧表記>" "<正式名>" で修正できます。');
    }
    return;
  }

  if (showOnly) {
    const chara = validateCharaName(positional[0]);
    const current = getCharacterPresets(presets, chara);
    const status = sourceSet.has(chara)
      ? "source.kt収録済"
      : officialDictSet.has(chara)
        ? "先行登録(公式辞書一致・Source.kt待機中)"
        : "先行登録(Source.kt待機中)";
    console.log(
      `${chara} (${status}): ${current.map((k) => LABEL_BY_KEY.get(k)).join(", ") || "(未登録)"}`,
    );
    return;
  }

  if (renameMode) {
    if (positional.length !== 2) {
      throw new Error('--rename には 2 つの引数（"<旧名>" "<新名>"）を指定してください。');
    }
    const oldName = validateCharaName(positional[0]);
    const newName = validateCharaName(positional[1]);
    if (oldName === newName) {
      throw new Error("変更前と変更後のキャラ名が同じです。");
    }
    if (!sourceSet.has(newName) && !officialDictSet.has(newName) && !allowPending) {
      throw new Error(
        `変更先の「${newName}」は public/data/source.kt（および公式キャラ名辞書）に存在しません。スペルを確認するか --pending を指定してください。`,
      );
    }
    const affected = renameCharacterAcrossPresets(presets, oldName, newName);
    if (affected.length === 0) {
      throw new Error(`「${oldName}」はどのプリセットにも登録されていません。`);
    }
    if (!dryRun) {
      savePresets(presets);
    }
    const prefix = dryRun ? "[dry-run] " : "";
    console.log(
      `${prefix}リネーム完了: 「${oldName}」 → 「${newName}」 (${affected.map((k) => LABEL_BY_KEY.get(k)).join(", ")})`,
    );
    return;
  }

  const [rawChara, ...aptTokens] = positional;
  const chara = validateCharaName(rawChara);
  const existingKeys = getCharacterPresets(presets, chara);

  if (opMode !== "remove" && !sourceSet.has(chara)) {
    if (officialDictSet.has(chara)) {
      console.log(
        `ℹ 「${chara}」は現在の source.kt に未収録ですが、公式キャラ名辞書と一致するため【先行登録】として扱います（Source.kt 反映後に自動有効化されます）。`,
      );
    } else if (allowPending) {
      console.log(
        `ℹ 「${chara}」を【先行登録】（Source.kt 待機中）として登録します（Source.kt 反映後に自動有効化されます）。`,
      );
    } else {
      throw new Error(
        `「${chara}」は public/data/source.kt（および公式キャラ名辞書）に存在しません。スペルを確認するか、Source.kt 反映前の先行登録として --pending を指定してください。`,
      );
    }
  } else if (opMode === "remove" && !sourceSet.has(chara) && existingKeys.length === 0) {
    throw new Error(`「${chara}」はどのプリセットにも登録されていません。`);
  }

  const targetKeys =
    opMode === "remove" && removeAll
      ? PRESET_DEFS.map((d) => d.key)
      : parseAptitudeArgs(aptTokens).keys;

  const res = applyCharacterUpdate(presets, chara, targetKeys, opMode);
  if (!dryRun && (res.added.length > 0 || res.removed.length > 0)) {
    savePresets(presets);
  }
  printDiffSummary(chara, res, dryRun);
}

main().catch((err) => {
  console.error(`エラー: ${err instanceof Error ? err.message : String(err)}`);
  process.exit(1);
});
