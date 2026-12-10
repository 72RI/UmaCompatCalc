"""Puzzle structure and board coordinate definitions (Python 3.15+)."""


class PuzzleStructure:
    """継承ツリー盤面の座標・重複検証グループ・ノードID定義。"""

    TARGET_CELLS: frozenset[tuple[int, int]] = frozenset({
        (0, 0), (0, 1), (0, 2),
                        (1, 2),
                (2, 1), (2, 2),
                        (3, 2),
    })

    CHECK_GROUPS: tuple[tuple[tuple[int, int], ...], ...] = (
        ((0, 0), (0, 1), (0, 2)),
        ((0, 0), (0, 1), (1, 2)),
        ((0, 0), (2, 1), (2, 2)),
        ((0, 0), (2, 1), (3, 2)),
        ((0, 1), (2, 1)),
        ((0, 2), (1, 2)),
        ((2, 2), (3, 2)),
    )

    NODE_MAPPING: frozendict[tuple[int, int], int] = frozendict({
        (0, 1): 2, (0, 2): 4,
                   (1, 2): 5,
        (2, 1): 3, (2, 2): 6,
                   (3, 2): 7,
    })

    @classmethod
    def is_target_cell(cls, row: int, col: int) -> bool:
        """指定座標が有効な盤面セルかどうかを返す。"""
        return (row, col) in cls.TARGET_CELLS

    @classmethod
    def get_node_id(cls, row: int, col: int) -> int | None:
        """指定座標に対応するノード ID（親・祖）を返す。"""
        return cls.NODE_MAPPING.get((row, col))
