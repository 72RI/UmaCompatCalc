import sys
from typing import List, Dict, Any
from PrettyPrint import PrettyPrintTree
from iro import Iro, ColorRGB

from umasearch.constants import TAG_CAUTION

class PrintNode:
    def __init__(self, val: Any):
        self.val = val
        self.children: List['PrintNode'] = []

def score2color(score: float) -> ColorRGB:
    if score <= 50:
        red, green, blue = 255, 0, 0
    elif score <= 150:
        red, green, blue = 255, 106, 0
    else:
        red, green, blue = 0, 255, 33
    return ColorRGB(red, green, blue)

def print_results(results: List[Dict], max_display: int = 5) -> None:
    sys.stdout.flush()
    if not results:
        print(f"{TAG_CAUTION}結果が見つかりませんでした。")
        return
    pt = PrettyPrintTree(lambda x: x.children, lambda x: x.val, color='', orientation=PrettyPrintTree.Horizontal)
    print("=" * 20 + "  探索結果  " + "=" * 20)
    for i, tree in enumerate(results[:max_display]):
        assignment = tree['assignment']
        score = tree['score']
        score_color = score2color(score)
        score_text = Iro([score_color, f"{int(score)}"], disable_rgb=False).str
        print(f"[順位 {i+1}] スコア: {score_text}")
        n1 = PrintNode(assignment[0])
        n2 = PrintNode(assignment[1])
        n3 = PrintNode(assignment[2])
        n4 = PrintNode(assignment[3])
        n5 = PrintNode(assignment[4])
        n6 = PrintNode(assignment[5])
        n7 = PrintNode(assignment[6])
        n1.children = [n2, n3]
        n2.children = [n4, n5]
        n3.children = [n6, n7]
        pt(n1)
        print()
    sys.stdout.flush()
