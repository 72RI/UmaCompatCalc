/** Parser and diff utility for mee1080/umaishow Source.kt. */

import { CodedError } from "../i18n/codedError";
import type { ParsedSourceData, SourceDiff } from "./types";

const CHARA_PATTERN = /const\s+val\s+chara\s*:\s*String\s*=\s*"""([\s\S]*?)"""/;
const RELATION_PATTERN = /const\s+val\s+relation\s*:\s*String\s*=\s*"""([\s\S]*?)"""/;

/**
 * Parse character -> compatibility elements map from Source.kt text.
 * Mirrors Python core/searcher.py parse_chara_data().
 */
export function parseCharaData(content: string): Map<string, Set<string>> {
  const match = CHARA_PATTERN.exec(content);
  const data = new Map<string, Set<string>>();
  if (!match) {
    return data;
  }

  const lines = match[1].trim().split(/\r?\n/);
  for (const rawLine of lines) {
    const line = rawLine.trim();
    if (!line) continue;
    const colonIdx = line.indexOf(":");
    if (colonIdx === -1) continue;

    const name = line.slice(0, colonIdx).trim();
    const elementsStr = line.slice(colonIdx + 1);
    const elements = new Set<string>();
    for (const part of elementsStr.split(",")) {
      const elem = part.trim();
      if (elem) {
        elements.add(elem);
      }
    }
    data.set(name, elements);
  }
  return data;
}

/**
 * Parse element -> score weight map from Source.kt text.
 */
export function parseElementScores(content: string): Map<string, number> {
  const match = RELATION_PATTERN.exec(content);
  const scores = new Map<string, number>();
  if (!match) {
    return scores;
  }

  const lines = match[1].trim().split(/\r?\n/);
  for (const rawLine of lines) {
    const line = rawLine.trim();
    if (!line) continue;
    const colonIdx = line.indexOf(":");
    if (colonIdx === -1) continue;

    const element = line.slice(0, colonIdx).trim();
    const scoreStr = line.slice(colonIdx + 1).trim();
    const parsed = Number.parseInt(scoreStr, 10);
    if (!Number.isNaN(parsed)) {
      scores.set(element, parsed);
    }
  }
  return scores;
}

/**
 * Full Source.kt parser returning character definitions, weights, and ordered names.
 */
export function parseSourceKt(content: string): ParsedSourceData {
  const characterData = parseCharaData(content);
  if (characterData.size === 0) {
    throw new CodedError(
      "err.source.missing_chara",
      undefined,
      "Source.kt 内に 'const val chara' の定義が見つかりません。",
    );
  }
  const elementScores = parseElementScores(content);
  if (elementScores.size === 0) {
    throw new CodedError(
      "err.source.missing_relation",
      undefined,
      "Source.kt 内に 'const val relation' の定義が見つかりません。",
    );
  }
  return {
    characterData,
    elementScores,
    characters: Array.from(characterData.keys()),
  };
}

function setsEqual(a: Set<string>, b: Set<string>): boolean {
  if (a.size !== b.size) return false;
  for (const item of a) {
    if (!b.has(item)) return false;
  }
  return true;
}

/**
 * Compute added and compatibility-updated characters between two Source.kt versions.
 * Mirrors Python core/storage.py update_file() diff calculation.
 */
export function diffCharaData(
  oldData: Map<string, Set<string>>,
  newData: Map<string, Set<string>>,
): SourceDiff {
  const addedCharacters: string[] = [];
  const updatedCharacters: string[] = [];

  for (const [name, newElements] of newData) {
    const oldElements = oldData.get(name);
    if (!oldElements) {
      addedCharacters.push(name);
    } else if (!setsEqual(oldElements, newElements)) {
      updatedCharacters.push(name);
    }
  }

  return { addedCharacters, updatedCharacters };
}
