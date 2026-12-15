/**
 * Append-only character ID ledger synchronizer.
 * Reads public/data/source.kt and appends any unseen characters to the END of
 * src/data/character-ids.json without ever reordering or reusing existing IDs.
 */

import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";

const SOURCE_PATH = resolve(process.cwd(), "public/data/source.kt");
const LEDGER_PATH = resolve(process.cwd(), "src/data/character-ids.json");

const CHARA_PATTERN = /const\s+val\s+chara\s*:\s*String\s*=\s*"""([\s\S]*?)"""/;

function parseCharaNames(sourceText) {
  const match = CHARA_PATTERN.exec(sourceText);
  if (!match) {
    throw new Error("Could not find 'const val chara' block in source.kt");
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
  return names;
}

const sourceText = readFileSync(SOURCE_PATH, "utf-8");
const sourceNames = parseCharaNames(sourceText);

let ledger = [];
if (existsSync(LEDGER_PATH)) {
  const parsed = JSON.parse(readFileSync(LEDGER_PATH, "utf-8"));
  if (!Array.isArray(parsed)) {
    throw new Error("src/data/character-ids.json must be a JSON array");
  }
  ledger = parsed;
}

const existing = new Set(ledger.filter((v) => typeof v === "string"));
const added = sourceNames
  .filter((name) => !existing.has(name))
  .sort((a, b) => (a < b ? -1 : a > b ? 1 : 0));

if (added.length > 0 || !existsSync(LEDGER_PATH)) {
  const nextLedger = [...ledger, ...added];
  writeFileSync(LEDGER_PATH, JSON.stringify(nextLedger, null, 2) + "\n", "utf-8");
  console.log(
    `Updated ${LEDGER_PATH}: total=${nextLedger.length}, appended=${added.length}`,
  );
  if (added.length > 0 && added.length <= 20) {
    console.log("Appended:", added.join(", "));
  }
} else {
  console.log(`No new characters to append (ledger total=${ledger.length}).`);
}
