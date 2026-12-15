/** Inheritance tree board coordinates, duplicate check groups, and score ranks. */

import type { CellKey, NodeId, ScoreRank, SlotNodeId } from "./types";

export const TARGET_CELLS: ReadonlySet<CellKey> = new Set<CellKey>([
  "0,0",
  "0,1",
  "0,2",
  "1,2",
  "2,1",
  "2,2",
  "3,2",
]);

/**
 * Board groups where duplicate fixed single characters are structurally invalid
 * (regardless of the parent/grandparent duplicate toggle).
 * Mirrors core/puzzle.py PuzzleStructure.CHECK_GROUPS.
 */
export const CHECK_GROUPS: readonly (readonly CellKey[])[] = [
  ["0,0", "0,1", "0,2"],
  ["0,0", "0,1", "1,2"],
  ["0,0", "2,1", "2,2"],
  ["0,0", "2,1", "3,2"],
  ["0,1", "2,1"],
  ["0,2", "1,2"],
  ["2,2", "3,2"],
];

export const NODE_MAPPING: Readonly<Record<Exclude<CellKey, "0,0">, SlotNodeId>> = {
  "0,1": 2,
  "0,2": 4,
  "1,2": 5,
  "2,1": 3,
  "2,2": 6,
  "3,2": 7,
};

export const CELL_BY_NODE: Readonly<Record<NodeId, CellKey>> = {
  1: "0,0",
  2: "0,1",
  3: "2,1",
  4: "0,2",
  5: "1,2",
  6: "2,2",
  7: "3,2",
};

export const SLOT_NODE_IDS: readonly SlotNodeId[] = [2, 3, 4, 5, 6, 7];

export const SLOT_NAME_I18N_KEYS: Readonly<Record<SlotNodeId, string>> = {
  2: "search.slot_name_p1",
  3: "search.slot_name_p2",
  4: "search.slot_name_g1",
  5: "search.slot_name_g2",
  6: "search.slot_name_g3",
  7: "search.slot_name_g4",
};

export interface BoardValidationResult {
  isValid: boolean;
  hasRoot: boolean;
  errorCells: Set<CellKey>;
}

/**
 * Validate fixed single-character assignments on the 7-node inheritance board.
 * Multi-candidate domain slots are excluded from duplicate-fixed errors, matching MainWindow.
 */
export function validateBoardSelection(
  fixedByCell: Partial<Record<CellKey, string | null | undefined>>,
): BoardValidationResult {
  const errorCells = new Set<CellKey>();

  for (const group of CHECK_GROUPS) {
    const counts = new Map<string, CellKey[]>();
    for (const cell of group) {
      const charName = fixedByCell[cell];
      if (!charName) continue;
      let list = counts.get(charName);
      if (!list) {
        list = [];
        counts.set(charName, list);
      }
      list.push(cell);
    }
    for (const cells of counts.values()) {
      if (cells.length > 1) {
        for (const cell of cells) {
          errorCells.add(cell);
        }
      }
    }
  }

  const hasRoot = Boolean(fixedByCell["0,0"]);
  return {
    isValid: hasRoot && errorCells.size === 0,
    hasRoot,
    errorCells,
  };
}

export function getScoreRank(score: number): ScoreRank {
  if (score <= 50) return "triangle";
  if (score <= 150) return "circle-dot";
  return "double-circle";
}
