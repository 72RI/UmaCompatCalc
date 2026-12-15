/** Dedicated Web Worker hosting CompatibilitySearcher off the UI thread. */

import { CompatibilitySearcher } from "./searcher";
import type {
  AssignmentTuple,
  G1RaceMap,
  ScoreBreakdown,
  SearchPuzzlePathOptions,
  SearchResult,
} from "./types";

export type EngineWorkerRequest =
  | {
      id: number;
      type: "init";
      sourceContent: string;
      g1Races: G1RaceMap;
      useRaceBonus: boolean;
      excluded: string[];
      profileName: string | null;
    }
  | {
      id: number;
      type: "reloadSource";
      sourceContent: string;
    }
  | {
      id: number;
      type: "setRaceMap";
      g1Races: G1RaceMap;
    }
  | {
      id: number;
      type: "setUseRaceBonus";
      enabled: boolean;
    }
  | {
      id: number;
      type: "setExcluded";
      excluded: string[];
      profileName: string | null;
    }
  | {
      id: number;
      type: "search";
      options: SearchPuzzlePathOptions;
    }
  | {
      id: number;
      type: "breakdown";
      assignment: AssignmentTuple;
      useRaceBonus?: boolean;
    };

export type EngineWorkerResponse =
  | {
      id: number;
      ok: true;
      type: "init";
      characters: string[];
      elementScoreCount: number;
    }
  | {
      id: number;
      ok: true;
      type: "reloadSource";
      characters: string[];
      elementScoreCount: number;
    }
  | {
      id: number;
      ok: true;
      type: "setRaceMap";
      availableCharacters: string[];
    }
  | {
      id: number;
      ok: true;
      type: "setUseRaceBonus";
      availableCharacters: string[];
    }
  | {
      id: number;
      ok: true;
      type: "setExcluded";
      availableCharacters: string[];
    }
  | {
      id: number;
      ok: true;
      type: "search";
      results: SearchResult[];
      elapsedMs: number;
    }
  | {
      id: number;
      ok: true;
      type: "breakdown";
      breakdown: ScoreBreakdown;
    }
  | {
      id: number;
      ok: false;
      error: string;
    };

let searcher: CompatibilitySearcher | null = null;

function requireSearcher(): CompatibilitySearcher {
  if (!searcher) {
    throw new Error("Search engine is not initialized.");
  }
  return searcher;
}

self.onmessage = (event: MessageEvent<EngineWorkerRequest>) => {
  const req = event.data;
  try {
    switch (req.type) {
      case "init": {
        searcher = new CompatibilitySearcher(req.sourceContent, req.g1Races);
        searcher.setUseRaceBonus(req.useRaceBonus);
        searcher.setExcludedCharacters(req.excluded, req.profileName);
        const res: EngineWorkerResponse = {
          id: req.id,
          ok: true,
          type: "init",
          characters: searcher.characters,
          elementScoreCount: searcher.elementScores.size,
        };
        self.postMessage(res);
        break;
      }
      case "reloadSource": {
        const s = requireSearcher();
        s.loadFromSource(req.sourceContent);
        const res: EngineWorkerResponse = {
          id: req.id,
          ok: true,
          type: "reloadSource",
          characters: s.characters,
          elementScoreCount: s.elementScores.size,
        };
        self.postMessage(res);
        break;
      }
      case "setRaceMap": {
        const s = requireSearcher();
        s.setG1RaceMap(req.g1Races);
        const res: EngineWorkerResponse = {
          id: req.id,
          ok: true,
          type: "setRaceMap",
          availableCharacters: s.getAvailableCharacters(),
        };
        self.postMessage(res);
        break;
      }
      case "setUseRaceBonus": {
        const s = requireSearcher();
        s.setUseRaceBonus(req.enabled);
        const res: EngineWorkerResponse = {
          id: req.id,
          ok: true,
          type: "setUseRaceBonus",
          availableCharacters: s.getAvailableCharacters(),
        };
        self.postMessage(res);
        break;
      }
      case "setExcluded": {
        const s = requireSearcher();
        s.setExcludedCharacters(req.excluded, req.profileName);
        const res: EngineWorkerResponse = {
          id: req.id,
          ok: true,
          type: "setExcluded",
          availableCharacters: s.getAvailableCharacters(),
        };
        self.postMessage(res);
        break;
      }
      case "search": {
        const s = requireSearcher();
        const t0 = performance.now();
        const results = s.searchPuzzlePath(req.options);
        const elapsedMs = performance.now() - t0;
        const res: EngineWorkerResponse = {
          id: req.id,
          ok: true,
          type: "search",
          results,
          elapsedMs,
        };
        self.postMessage(res);
        break;
      }
      case "breakdown": {
        const s = requireSearcher();
        const breakdown = s.calculateTreeBreakdown(req.assignment, req.useRaceBonus);
        const res: EngineWorkerResponse = {
          id: req.id,
          ok: true,
          type: "breakdown",
          breakdown,
        };
        self.postMessage(res);
        break;
      }
    }
  } catch (err) {
    const res: EngineWorkerResponse = {
      id: req.id,
      ok: false,
      error: err instanceof Error ? err.message : String(err),
    };
    self.postMessage(res);
  }
};
