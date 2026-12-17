/** Core domain types for the UmaCompatCalc compatibility engine. */

export type NodeId = 1 | 2 | 3 | 4 | 5 | 6 | 7;
export type SlotNodeId = 2 | 3 | 4 | 5 | 6 | 7;

export type CellKey = "0,0" | "0,1" | "0,2" | "1,2" | "2,1" | "2,2" | "3,2";

export type AssignmentTuple = [
  child: string,
  parent1: string,
  parent2: string,
  grand1: string,
  grand2: string,
  grand3: string,
  grand4: string,
];

export interface SearchResult {
  score: number;
  assignment: AssignmentTuple;
}

export interface RacePairDetail {
  pair: [string, string];
  label: "p1-p2" | "p1-g1" | "p1-g2" | "p2-g3" | "p2-g4";
  bonus: number;
  commonRaces: string[];
}

export interface ScoreBreakdown {
  total: number;
  baseCompat: number;
  raceBonusTotal: number;
  childParent1: number;
  childParent2: number;
  parent1Parent2: number;
  leftGrand1: number;
  leftGrand2: number;
  rightGrand3: number;
  rightGrand4: number;
  racePairs: RacePairDetail[];
}

export interface ParsedSourceData {
  characterData: Map<string, Set<string>>;
  elementScores: Map<string, number>;
  characters: string[];
}

export interface SourceDiff {
  addedCharacters: string[];
  updatedCharacters: string[];
}

export interface SolveTreeOptions {
  fixedNodes: Partial<Record<NodeId, string>>;
  allowDuplicates: boolean;
  maxResults?: number;
  timeLimitSec?: number;
  maxPerParent?: number | null;
  domainNodes?: Partial<Record<SlotNodeId, readonly string[]>>;
  useRaceBonus?: boolean;
}

export interface SearchPuzzlePathOptions {
  rootCharacter: string;
  partialNodes?: Partial<Record<SlotNodeId, string>>;
  allowDuplicates: boolean;
  maxResults?: number;
  timeLimitSec?: number;
  maxPerParent?: number | null;
  domainNodes?: Partial<Record<SlotNodeId, readonly string[]>>;
  useRaceBonus?: boolean;
}

export type ScoreRank = "triangle" | "circle-dot" | "double-circle";

export type G1RaceMap = Record<string, readonly string[]>;
export type RaceSchedule = Record<string, Record<string, readonly string[]>>;
