"""Puzzle structure and board coordinate definitions."""

from typing import List, Dict, Tuple, Optional, FrozenSet

class PuzzleStructure:
    """PuzzleStructure Class"""
    TARGET_CELLS: FrozenSet[Tuple[int, int]] = frozenset({
                (0, 0), (0, 1), (0, 2),
                                (1, 2),
                        (2, 1), (2, 2),
                                (3, 2)})

    CHECK_GROUPS: List[List[Tuple[int, int]]] = [
                [(0, 0), (0, 1), (0, 2)],
                [(0, 0), (0, 1), (1, 2)],
                [(0, 0), (2, 1), (2, 2)],
                [(0, 0), (2, 1), (3, 2)],
                [(0, 1), (2, 1)],
                [(0, 2), (1, 2)],
                [(2, 2), (3, 2)]]

    NODE_MAPPING: Dict[Tuple[int, int], int] = {
                (0, 1): 2, (0, 2): 4,
                           (1, 2): 5,
                (2, 1): 3, (2, 2): 6,
                           (3, 2): 7}

    @classmethod
    def is_target_cell(cls, row: int, col: int) -> bool:
        """is_target_cell function"""
        return (row, col) in cls.TARGET_CELLS

    @classmethod
    def get_node_id(cls, row: int, col: int) -> Optional[int]:
        """get_node_id function"""
        return cls.NODE_MAPPING.get((row, col))
