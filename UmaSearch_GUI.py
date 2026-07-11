# pylint: disable=too-many-lines too-many-statements too-many-locals too-many-arguments too-many-return-statements too-many-branches too-many-positional-arguments too-many-instance-attributes

"""
ウマ娘プリティーダービーの「継承イベント」で最も相性の良い祖父母・親の組み合わせを探すツールのGUI版。

# 動作には以下のライブラリが必要です:
  - PySide6 : GUIの描画に使用します。
  - requests : GitHub上のデータベースからキャラクター情報やゲーム内ステータス・相性を取得するために使用します。
  - bitarray : ゲーム内ステータスや相性をビット配列に変換して処理を高速に行うために使用します。
  - pyzstd : ビット配列をローカルキャッシュとして圧縮・解凍するために使用します(Python3.14以上では標準ライブラリ(compression.zstd)を使用します)。

# 使用データの配置先:
  - データは次のパスに配置されます : <USER>/AppData/Local/UmaSearch/
  - 使用しない場合は、フォルダを削除することができます(後述の方法を使用できます)。

# ファイル名変更による処理内容の変更(小ネタ)
  - ファイル名に"offline"の文字列を入れて実行した場合、オンラインデータの更新確認を行わずに起動します。
  - ファイル名に"reset"の文字列を入れて実行した場合、データフォルダの内容を全て削除したのち、起動します。オンラインデータの強制再取得を意図しています。
  - ファイル名に"delete"の文字列を入れて実行した場合、データフォルダの内容とフォルダ自体の削除を試みます。起動は行いません。

# 使い方
  - 最低限、子のウマ娘を選択して探索で結果が出力されます。デフォルトでは親と祖に同じウマ娘を選択しません。また、同じ親ペアを持つ親祖ツリーは1つに制限されています。探索結果は10件出力されます。結果が10件に満たない場合、10件以下の出力となる可能性も存在します。
  - 親祖に同じウマ娘を入れることを容認する場合、"親祖の重複を許可"のチェックボックスを"はい"に切り替えて探索してください。
  - 同じ親ペアで祖の組み合わせが違うものを容認する場合、"同一の親ペア数"の数値欄を増やしてください。上限は下記の探索結果出力数によって変動します。
  - 探索結果出力数を増やしたい場合、"探索拡張"のチェックボックスを入れて、数値欄を増やしてください。上限は100に制限しています。
  - 所持していないウマ娘や意図的に探索処理から除外したいウマ娘を除外キャラクターファイル(.txt)としてインポートすることで探索に制限をかけることができます。ファイル内容はウマ娘名のカンマ区切りで記載します。"除外ファイルの新規作成"ボタンで実行パスにtxtファイルを生成します。デフォルトとして使用してください。
  - 「親祖の特定の場所に、ある適性(長距離orマイルor芝orダートetc.)のウマ娘を指定して探索したい」→できます。各親祖ボックスの横にあるファイル選択ボタンから、除外ファイルと同様に、任意のウマ娘名をカンマ区切りで入力したファイルを個別に指定してください。そのボックスはそのファイル内のウマ娘に制限された状態で探索されます。
  - 「子と祖のような関係に同じウマ娘を入れたい」→できません。ここでは相性0になる組み合わせは探索ボタンを無効化する処理を行っています。

"""

import json
import time
import sys
import os
import traceback
import subprocess
from typing import List, Dict, Set, Optional, Tuple, FrozenSet
from re import search, DOTALL
from math import comb as nCr
from itertools import combinations, product
if sys.version_info >= (3, 14):
    from compression.zstd import compress, decompress
else:
    from pyzstd import compress, decompress
from heapq import heappush, heapreplace
from pathlib import Path as P
from requests import get
from bitarray import bitarray
from bitarray.util import int2ba, ba2int
from PySide6.QtCore import (
    Qt, QRect, QSize, QPoint, QPropertyAnimation, Signal, QTimer,
    QEasingCurve, QThread, QAbstractAnimation, QObject
)
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QGridLayout, QScrollArea,
    QPushButton, QSizePolicy, QLayout, QLabel, QVBoxLayout,
    QGraphicsOpacityEffect, QFrame, QComboBox, QHBoxLayout,
    QFileDialog, QStyle, QSpinBox, QCheckBox, QAbstractSpinBox,
    QMessageBox
)

CURRENT_EXE_NAME = P(sys.argv[0]).name.lower()
_keywords = ["reset", "delete", "offline"]
_found_keywords = [kw for kw in _keywords if kw in CURRENT_EXE_NAME]
if len(_found_keywords) > 1:
    IS_RESET = False
    IS_DELETE = False
    IS_OFFLINE = False
else:
    IS_RESET = "reset" in _found_keywords
    IS_DELETE = "delete" in _found_keywords
    IS_OFFLINE = "offline" in _found_keywords

OWNER = "mee1080"
REPO = "umaishow"
BRANCH = "main"
FILE_PATH = "core/src/commonMain/kotlin/io/github/mee1080/umaishow/data/Source.kt"
APP_NAME = "UmaSearch"

class PuzzleStructure:
    """PuzzleStructure Class"""
    TARGET_CELLS: FrozenSet[Tuple[int, int]] = frozenset({
                (0, 0), (0, 1), (0, 2),
                                (1, 2),
                        (2, 1), (2, 2),
                                (3, 2)})

    CHECK_GROUPS: List[List[Tuple[int, int]]] = [
                [(0,0), (0,1), (0,2)],
                [(0,0), (0,1), (1,2)],
                [(0,0), (2,1), (2,2)],
                [(0,0), (2,1), (3,2)],
                [(0,1), (2,1)],
                [(0,2), (1,2)],
                [(2,2), (3,2)]]

    NODE_MAPPING: Dict[Tuple[int, int], int] = {
                (0, 1): 2, (0, 2): 4,
                           (1, 2): 5,
                (2, 1): 3, (2, 2): 6,
                           (3, 2): 7}

    TARGET_CELLS: FrozenSet[Tuple[int, int]]
    CHECK_GROUPS: List[List[Tuple[int, int]]]
    NODE_MAPPING: Dict[Tuple[int, int], int]

    @classmethod
    def is_target_cell(cls, row:int, col:int) -> bool:
        """is_target_cell function"""
        return (row, col) in cls.TARGET_CELLS

    @classmethod
    def get_node_id(cls, row:int, col:int) -> Optional[int]:
        """get_node_id function"""
        return cls.NODE_MAPPING.get((row, col))

THEME_PALETTE = {
    "light": {
        "bg_main": "#FFE97F",
        "bg_base": "#f5f5f5",
        "text_main": "#000000",
        "bg_box": "#ffffff",
        "border_box": "#cccccc",
        "bg_box_hover": "#f0f0f0",
        "border_box_hover": "#999999",
        "bg_input": "#ffffff",
        "bg_input_hover": "#f0f0f0",
        "bg_input_disabled": "#e0e0e0",
        "text_input_disabled": "#888888",
        "bg_error": "#ffcccc",
        "bg_grid_cell": "#fafafa",
        "border_grid_cell": "#dddddd",
        "bg_toast": "#333333",
        "text_toast": "#ffffff",
        "border_toast": "#555555",
        "bg_toast_btn": "#555555",
        "border_toast_btn": "#777777",
        "bg_toast_btn_hover": "#666666",
        "bg_toggle_checked": "#b2ebf2",
        "border_toggle_checked": "#0097a7",
        "bg_toggle_checked_hover": "#a3dce3",
        "bg_popup_btn": "#eeeeee",
    },
    "dark": {
        "bg_main": "#2b2b2b",
        "bg_base": "#121212",
        "text_main": "#e0e0e0",
        "bg_box": "#1e1e1e",
        "border_box": "#444444",
        "bg_box_hover": "#2a2a2a",
        "border_box_hover": "#666666",
        "bg_input": "#2c2c2c",
        "bg_input_hover": "#3c3c3c",
        "bg_input_disabled": "#222222",
        "text_input_disabled": "#777777",
        "bg_error": "#660000",
        "bg_grid_cell": "#252525",
        "border_grid_cell": "#444444",
        "bg_toast": "#e0e0e0",
        "text_toast": "#111111",
        "border_toast": "#aaaaaa",
        "bg_toast_btn": "#cccccc",
        "border_toast_btn": "#999999",
        "bg_toast_btn_hover": "#bbbbbb",
        "bg_toggle_checked": "#005662",
        "border_toggle_checked": "#00838f",
        "bg_toggle_checked_hover": "#006064",
        "bg_popup_btn": "#333333",
    }
}

def get_global_stylesheet(is_dark: bool) -> str:
    """get_global_stylesheet function"""
    p = THEME_PALETTE["dark" if is_dark else "light"]
    return f"""
        QWidget {{
            color: {p["text_main"]};
            font-family: sans-serif;
        }}
        QMainWindow {{
            background-color: {p["bg_base"]};
        }}
        #CentralWidget {{
            background-color: {p["bg_main"]};
        }}
        #ClickableBox {{
            background-color: {p["bg_box"]};
            border: 1px solid {p["border_box"]};
            border-radius: 8px;
        }}
        #ClickableBox:hover {{
            background-color: {p["bg_box_hover"]};
            border: 1px solid {p["border_box_hover"]};
        }}
        ResultGridWidget[is_thumbnail="true"] QLabel[is_grid_cell="true"] {{
            font-size: 10px; font-weight: bold; border: 1px solid {p["border_grid_cell"]};
            background-color: {p["bg_grid_cell"]}; border-radius: 3px;
        }}
        ResultGridWidget[is_thumbnail="false"] QLabel[is_grid_cell="true"] {{
            font-size: 16px; font-weight: bold; border: 1px solid {p["border_grid_cell"]};
            background-color: {p["bg_grid_cell"]}; border-radius: 3px;
        }}
        QLabel[is_grid_cell_empty="true"] {{
            background: transparent;
            border: none;
        }}
        #LightboxPopup {{
            background-color: {p["bg_box"]};
            border-radius: 12px;
            border: 1px solid {p["border_box"]};
        }}
        #PopupTitle {{
            font-size: 24px;
            font-weight: bold;
            border: none;
        }}
        #PopupCloseBtn {{
            background-color: {p["bg_popup_btn"]};
            border-radius: 5px;
            font-weight: bold;
            padding: 4px;
        }}
        QComboBox, QSpinBox, QPushButton {{
            background-color: {p["bg_input"]};
            border: 1px solid {p["border_box"]};
            border-radius: 4px;
            padding: 4px;
        }}
        QCheckBox {{
            background-color: {p["bg_box"]};
            border: 1px solid {p["border_box"]};
            border-radius: 4px;
            padding: 4px;
        }}
        QComboBox:hover, QSpinBox:hover, QPushButton:hover, QCheckBox:hover {{
            background-color: {p["bg_input_hover"]};
        }}
        QPushButton:pressed {{
            padding-top: 5px;
            padding-left: 5px;
            padding-bottom: 3px;
            padding-right: 3px;
        }}
        QPushButton:disabled,
        QComboBox:disabled,
        QSpinBox:disabled,
        QCheckBox:disabled {{
            background-color: {p["bg_input_disabled"]};
            color: {p["text_input_disabled"]};
        }}
        QComboBox[error="true"] {{
            background-color: {p["bg_error"]};
        }}
        QPushButton#ToggleBtn:checked {{
            background-color: {p["bg_toggle_checked"]};
            border: 1px solid {p["border_toggle_checked"]};
            font-weight: bold;
        }}
        QPushButton#ToggleBtn:checked:hover {{
            background-color: {p["bg_toggle_checked_hover"]};
        }}
        QScrollArea, #FlowContainer {{
            background-color: transparent;
            border: none;
        }}
        #ToastNotification {{
            background-color: {p["bg_toast"]};
            border-radius: 8px;
            border: 1px solid {p["border_toast"]};
        }}
        #ToastNotification QLabel {{
            color: {p["text_toast"]};
            font-weight: bold;
            border: none;
            background: transparent;
        }}
        #ToastNotification QPushButton {{
            background-color: {p["bg_toast_btn"]};
            color: {p["text_toast"]};
            border: 1px solid {p["border_toast_btn"]};
            border-radius: 4px;
            padding: 4px 12px;
            font-weight: bold;
        }}
        #ToastNotification QPushButton:hover {{
            background-color: {p["bg_toast_btn_hover"]};
        }}
        QLabel#BoxTitle {{
            font-weight: bold;
            font-size: 12px;
            border: none;
            background: transparent;
        }}
        QComboBox QAbstractItemView {{
            background-color: {p["bg_input"]};
            color: {p["text_main"]};
            selection-background-color: {p["bg_box_hover"]};
            border: 1px solid {p["border_box"]};
        }}
    """

def get_data_dir():
    """get_data_dir function"""
    return P(os.environ.get("LOCALAPPDATA", P.home())) / APP_NAME

def _get_settings_file():
    """_get_settings_file function"""
    return get_data_dir() / "settings.json"

def _get_cache_file():
    """_get_cache_file function"""
    return get_data_dir() / "matrix_cache.bin"

def load_settings():
    """load_settings function"""
    f = _get_settings_file()
    if not f.exists():
        return {}
    try:
        with open(f, 'r', encoding="utf-8") as fp:
            return json.load(fp)
    except Exception: # pylint: disable=broad-exception-caught
        return {}

def _load_history():
    """_load_history function"""
    settings = load_settings()
    return settings.get("update_history", [])

def save_settings(data):
    """save_settings function"""
    f = _get_settings_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    current_settings = load_settings()
    current_settings.update(data)
    with open(f, 'w', encoding="utf-8") as fp:
        json.dump(current_settings, fp, indent=2)

def _save_history(hist):
    """_save_history function"""
    save_settings({"update_history": hist})

def _is_rate_limited():
    """_is_rate_limited function"""
    hist = _load_history()
    if not hist:
        return False
    if time.time() - hist[-1] < 180:
        return True
    return False

def _record_update_timestamp():
    """_record_update_timestamp function"""
    hist = _load_history()
    hist.append(time.time())
    if len(hist) > 1:
        hist = hist[-1:]
    _save_history(hist)

def update_file(local_file: P, sha_file: P, force: bool = False) -> bool:
    """update_file function"""
    if IS_OFFLINE:
        print("スキップ : オフラインモードのため")
        return False
    if not force and _is_rate_limited():
        print("スキップ : 前回チェックから3分経過していないため")
        return False
    try:
        url = f"https://api.github.com/repos/{OWNER}/{REPO}/commits"
        params = {"path": FILE_PATH, "per_page": 1, "sha": BRANCH}
        r = get(url, params=params, timeout=(3, 5))
        r.raise_for_status()
        _record_update_timestamp()
        latest_sha = r.json()[0]["sha"]
        local_sha = sha_file.read_text().strip() if sha_file.exists() else None
        if local_sha != latest_sha:
            print("更新あり → ダウンロードします")
            raw_url = f"https://raw.githubusercontent.com/{OWNER}/{REPO}/{BRANCH}/{FILE_PATH}"
            data = get(raw_url, timeout=(3, 10)).text
            local_file.parent.mkdir(parents=True, exist_ok=True)
            local_file.write_text(data, encoding="utf-8")
            sha_file.write_text(latest_sha)
            return True
        print("更新なし")
        return False
    except Exception as e: # pylint: disable=broad-exception-caught
        print(f"更新チェック中にエラーが発生しました: {e}")
        return False

class CompatibilitySearcher:
    """CompatibilitySearcher Class"""
    def __init__(self, source_file_path: str):
        """__init__ function"""
        self.source_path = P(source_file_path)
        self.character_data: Dict[str, Set[str]] = {}
        self.element_scores: Dict[str, int] = {}
        self.characters: List[str] = []
        self.character_masks: Dict[str, int] = {}
        self.bit_scores: List[int] = []
        self._load_data_from_source()
        self.excluded_chars: Set[str] = set()
        self.last_exclude_file_path: Optional[str] = None
        self.ba_2d = None
        self.ba_3d = None
        self.char_to_index = {}
        self.has_matrix_cache = False
        self._score_cache = {}

    def _get_2d_idx(self, num_chars: int, i: int, j: int) -> int:
        """_get_2d_idx function"""
        return i * num_chars - i * (i + 1) // 2 + j - i - 1

    def _get_3d_idx(self, num_chars: int, i: int, j: int, k: int) -> int:
        """_get_3d_idx function"""
        return nCr(num_chars, 3) - nCr(num_chars - i, 3) + nCr(num_chars - i - 1, 2) \
            - nCr(num_chars - j, 2) + (k - j - 1)

    def _load_data_from_source(self):
        """_load_data_from_source function"""
        if not self.source_path.exists():
            raise FileNotFoundError(f"ソースファイルが見つかりません: {self.source_path}")
        try:
            with open(self.source_path, 'r', encoding='utf-8') as f:
                content = f.read()
            self.character_data.clear()
            self.element_scores.clear()
            chara_match = search(r'const val chara: String = """(.*?)"""', content, DOTALL)
            if not chara_match:
                raise ValueError("ソースファイル内に \'const val chara\' の定義が見つかりません。")
            chara_lines = chara_match.group(1).strip().split('\n')
            for line in chara_lines:
                line = line.strip()
                if not line or ':' not in line:
                    continue
                name, elements_str = line.split(':', 1)
                name = name.strip()
                elements = {elem.strip() for elem in elements_str.split(',') if elem.strip()}
                self.character_data[name] = elements
            self.characters = list(self.character_data.keys())
            print(f"キャラクターデータ読み込み: {len(self.characters)}キャラクター")
            relation_match = search(r'const val relation: String = """(.*?)"""', content, DOTALL)
            if not relation_match:
                raise ValueError("ソースファイル内に \'const val relation\' の定義が見つかりません。")
            relation_lines = relation_match.group(1).strip().split('\n')
            for line in relation_lines:
                line = line.strip()
                if not line or ':' not in line:
                    continue
                element, score_str = line.split(':', 1)
                try:
                    self.element_scores[element.strip()] = int(score_str.strip())
                except ValueError:
                    print(f"要素 '{element}' の点数 '{score_str}' を数値に変換できませんでした。")
            print(f"要素スコアデータ読み込み: {len(self.element_scores)}要素")
            self._build_bitmasks()
        except Exception as e:
            raise RuntimeError(f"ソースファイルの解析中にエラーが発生しました: {e}") from e

    def load_excluded_characters(self, file_path: str) -> bool:
        """load_excluded_characters function"""
        try:
            clean_path = file_path.strip('"\'')
            abs_path = str(P(clean_path).resolve())
            with open(abs_path, 'r', encoding='utf-8') as f:
                content = f.read()
                excluded = {name.strip() for name in content.split(',') if name.strip()}
                self.excluded_chars = excluded
                self.last_exclude_file_path = abs_path
                print(f"除外キャラクターを読み込みました: {len(self.excluded_chars)}人")
                return True
        except FileNotFoundError:
            print(f"除外キャラクターファイルが見つかりません: {file_path}")
            return False
        except Exception as e: # pylint: disable=broad-exception-caught
            print(f"除外キャラクターファイルの読み込み中にエラーが発生しました: {e}")
            return False

    def get_available_characters(self) -> List[str]:
        """get_available_characters function"""
        return [c for c in self.characters if c not in self.excluded_chars]

    def build_and_save_matrix(self, cache_path: str):
        """build_and_save_matrix function"""
        ba_2d = bitarray()
        ba_3d = bitarray()
        for c1, c2 in combinations(self.characters, 2):
            score = self._calc_score_from_mask(self.character_masks[c1] & self.character_masks[c2])
            ba_2d.extend(int2ba(score, length=8))
        for c1, c2, c3 in combinations(self.characters, 3):
            score = self._calc_score_from_mask(self.character_masks[c1] & self.character_masks[c2] & self.character_masks[c3])
            ba_3d.extend(int2ba(score, length=8))
        full_ba = ba_2d + ba_3d
        compressed_data = compress(full_ba.tobytes())
        with open(cache_path, 'wb') as file:
            file.write(compressed_data)
        print("キャッシュの保存が完了しました")

    def load_matrix(self, cache_path: str) -> bool:
        """load_matrix function"""
        try:
            with open(cache_path, 'rb') as file:
                compressed_data = file.read()
            decompressed_data = decompress(compressed_data)
            full_ba = bitarray()
            full_ba.frombytes(decompressed_data)
            num_chars = len(self.characters)
            num_2d = nCr(num_chars, 2)
            expected_bits = (num_2d + nCr(num_chars, 3)) * 8
            if len(full_ba) < expected_bits:
                return False
            self.ba_2d = full_ba[:num_2d * 8]
            self.ba_3d = full_ba[num_2d * 8:]
            self.char_to_index = {c: i for i, c in enumerate(self.characters)}
            self.has_matrix_cache = True
            print("キャッシュを読み込みました")
            return True
        except Exception as e: # pylint: disable=broad-exception-caught
            print(f"キャッシュの読み込みに失敗しました: {e}")
            return False

    def _build_bitmasks(self):
        """_build_bitmasks function"""
        all_elements = sorted(list(set().union(*self.character_data.values())))
        element_map = {e: i for i, e in enumerate(all_elements)}
        self.bit_scores = [self.element_scores.get(e, 1) for e in all_elements]
        self.character_masks = {}
        for name, elems in self.character_data.items():
            mask = 0
            for e in elems:
                if e in element_map:
                    mask |= (1 << element_map[e])
            self.character_masks[name] = mask

    def _common_elements_score(self, chars: List[str]) -> int:
        """_common_elements_score function"""
        n_chars = len(chars)
        if n_chars == 0:
            return 0
        if n_chars == 1:
            return self._calc_score_from_mask(self.character_masks.get(chars[0], 0))
        def fallback_score():
            """fallback_score function"""
            first = chars[0]
            if first not in self.character_masks:
                return 0
            mask = self.character_masks[first]
            for c in chars[1:]:
                if c not in self.character_masks:
                    return 0
                mask &= self.character_masks[c]
                if mask == 0:
                    return 0
            return self._calc_score_from_mask(mask)
        if not getattr(self, 'has_matrix_cache', False):
            return fallback_score()
        indices = []
        for c in chars:
            if c not in self.char_to_index:
                return fallback_score()
            indices.append(self.char_to_index[c])
        indices.sort()
        if len(set(indices)) < n_chars:
            return 0
        num_chars = len(self.characters)
        if n_chars == 2:
            idx = self._get_2d_idx(num_chars, indices[0], indices[1])
            return ba2int(self.ba_2d[idx * 8 : (idx + 1) * 8])
        if n_chars == 3:
            idx = self._get_3d_idx(num_chars, indices[0], indices[1], indices[2])
            return ba2int(self.ba_3d[idx * 8 : (idx + 1) * 8])
        return fallback_score()

    def _calc_score_from_mask(self, mask: int) -> int:
        """_calc_score_from_mask function"""
        if mask in self._score_cache:
            return self._score_cache[mask]
        orig_mask = mask
        score = 0
        while mask:
            lowbit = mask & -mask
            score += self.bit_scores[lowbit.bit_length() - 1]
            mask ^= lowbit
        self._score_cache[orig_mask] = score
        return score

    def _get_branch_candidates(
        self,
        v1: str,
        vp: str,
        domain_g1: List[str],
        domain_g2: List[str],
        fixed_g1: Optional[str] = None,
        fixed_g2: Optional[str] = None
    ) -> Tuple[int, List[Tuple[str, str, int]]]:
        """_get_branch_candidates function"""
        candidates = []
        if fixed_g1 and fixed_g2:
            s1 = self._common_elements_score([v1, vp, fixed_g1])
            s2 = self._common_elements_score([v1, vp, fixed_g2])
            total = s1 + s2
            return total, [(min(fixed_g1, fixed_g2), max(fixed_g1, fixed_g2), total)]
        if fixed_g1 or fixed_g2:
            fixed_g = fixed_g1 if fixed_g1 else fixed_g2
            if fixed_g is None:
                return 0, []
            domain_g = domain_g2 if fixed_g1 else domain_g1
            possible_g = [g for g in domain_g if g not in (v1, vp)]
            s1 = self._common_elements_score([v1, vp, fixed_g])
            for g in possible_g:
                if g == fixed_g:
                    continue
                s2 = self._common_elements_score([v1, vp, g])
                candidates.append((min(fixed_g, g), max(fixed_g, g), s1 + s2))
            sorted_candidates = sorted(candidates, key=lambda x: x[2], reverse=True)
            max_score = sorted_candidates[0][2] if sorted_candidates else 0
            return max_score, sorted_candidates
        possible_g1 = [g for g in domain_g1 if g not in (v1, vp)]
        possible_g2 = [g for g in domain_g2 if g not in (v1, vp)]
        base_mask = self.character_masks.get(v1, 0) & self.character_masks.get(vp, 0)
        if possible_g1 == possible_g2:
            single_scores = []
            for g in possible_g1:
                mask = base_mask & self.character_masks.get(g, 0)
                single_scores.append((self._calc_score_from_mask(mask), g))
            single_scores.sort(key=lambda x: x[0], reverse=True)
            for (s1, g1), (s2, g2) in combinations(single_scores, 2):
                candidates.append((min(g1, g2), max(g1, g2), s1 + s2))
        else:
            g1_scores = [
                (self._calc_score_from_mask(base_mask & self.character_masks.get(g, 0)), g) # pylint: disable=line-too-long
                for g in possible_g1
            ]
            g2_scores = [
                (self._calc_score_from_mask(base_mask & self.character_masks.get(g, 0)), g) # pylint: disable=line-too-long
                for g in possible_g2
            ]
            for (s1, g1), (s2, g2) in product(g1_scores, g2_scores):
                if g1 == g2:
                    continue
                candidates.append((min(g1, g2), max(g1, g2), s1 + s2))
            unique_cands = {}
            for g1, g2, s in candidates:
                if (g1, g2) not in unique_cands or unique_cands[(g1, g2)] < s:
                    unique_cands[(g1, g2)] = s
            candidates = [(g1, g2, s) for (g1, g2), s in unique_cands.items()]
        sorted_candidates = sorted(candidates, key=lambda x: x[2], reverse=True)
        max_score = sorted_candidates[0][2] if sorted_candidates else 0
        return max_score, sorted_candidates

    def solve_tree_puzzle(
        self,
        fixed_nodes: Dict[int, str],
        allow_duplicates: bool,
        max_results: int = 10,
        time_limit: int = 120,
        max_per_parent: Optional[int] = None,
        domain_nodes: Optional[Dict[int, List[str]]] = None
    ) -> List[Dict]:
        """solve_tree_puzzle function"""
        if domain_nodes is None:
            domain_nodes = {}
        start_time = time.time()
        available_chars = self.get_available_characters()
        v1 = fixed_nodes.get(1)
        if not v1:
            raise ValueError("The root node (1) is required.")
        v2_domain = [fixed_nodes[2]] if 2 in fixed_nodes else domain_nodes.get(2, available_chars)
        v3_domain = [fixed_nodes[3]] if 3 in fixed_nodes else domain_nodes.get(3, available_chars)
        domain_4 = domain_nodes.get(4, available_chars)
        domain_5 = domain_nodes.get(5, available_chars)
        domain_6 = domain_nodes.get(6, available_chars)
        domain_7 = domain_nodes.get(7, available_chars)
        left_branch_info = {}
        for vp in v2_domain:
            if vp == v1:
                continue
            left_branch_info[vp] = self._get_branch_candidates(
                v1, vp,
                domain_4, domain_5,
                fixed_nodes.get(4), fixed_nodes.get(5)
            )
        right_branch_info = {}
        for vp in v3_domain:
            if vp == v1:
                continue
            right_branch_info[vp] = self._get_branch_candidates(
                v1, vp,
                domain_6, domain_7,
                fixed_nodes.get(6), fixed_nodes.get(7)
            )
        is_symmetric_search = (
            not any(k in fixed_nodes for k in [2, 3, 4, 5, 6, 7])
            and domain_nodes.get(2) == domain_nodes.get(3)
            and domain_nodes.get(4) == domain_nodes.get(6)
            and domain_nodes.get(5) == domain_nodes.get(7)
        )
        parent_pairs = []
        v1_pair_cache = {vp: self._common_elements_score([v1, vp]) for vp in available_chars}
        for v2, v3 in product(v2_domain, v3_domain):
            if v1 in (v2, v3) or v2 == v3:
                continue
            if is_symmetric_search and v2 > v3:
                continue
            base = v1_pair_cache[v2] + v1_pair_cache[v3] + self._common_elements_score([v2, v3])
            ub = base + left_branch_info[v2][0] + right_branch_info[v3][0]
            parent_pairs.append((ub, base, v2, v3))
        parent_pairs.sort(key=lambda x: x[0], reverse=True)
        results = []
        min_score_in_k = -1
        count = 0
        for ub, base, v2, v3 in parent_pairs:
            count += 1
            if count % 100 == 0 and time.time() - start_time > time_limit:
                print("The time limit has been reached.")
                break
            if len(results) >= max_results and ub <= min_score_in_k:
                break
            pair_count = 0
            for v4, v5, s_left in left_branch_info[v2][1]:
                if max_per_parent is not None and pair_count >= max_per_parent:
                    break
                if len(results) >= max_results and (
                    base + s_left + right_branch_info[v3][0]
                ) <= min_score_in_k:
                    break
                for v6, v7, s_right in right_branch_info[v3][1]:
                    total_score = base + s_left + s_right
                    if len(results) >= max_results and total_score <= min_score_in_k:
                        break
                    left_branch = (v2, v4, v5)
                    right_branch = (v3, v6, v7)
                    if left_branch > right_branch:
                        left_branch, right_branch = right_branch, left_branch
                    assignment = (
                        v1,
                        left_branch[0],
                        right_branch[0],
                        left_branch[1],
                        left_branch[2],
                        right_branch[1],
                        right_branch[2]
                    )
                    if not allow_duplicates and len(set(assignment)) < 7:
                        continue
                    is_added = False
                    if len(results) < max_results:
                        heappush(results, (total_score, assignment))
                        is_added = True
                    elif total_score > min_score_in_k:
                        heapreplace(results, (total_score, assignment))
                        min_score_in_k = results[0][0]
                        is_added = True
                    if len(results) >= max_results:
                        min_score_in_k = results[0][0]
                    if is_added:
                        pair_count += 1
                        if max_per_parent is not None and pair_count >= max_per_parent:
                            break
        final_list = sorted(results, key=lambda x: x[0], reverse=True)
        return [{"score": r[0], "assignment": r[1]} for r in final_list]

    def search_puzzle_path(
        self,
        root_character: str,
        partial_nodes: Dict[int, str],
        allow_duplicates: bool,
        domain_nodes: Optional[Dict[int, List[str]]] = None,
        **kwargs
    ) -> List[Dict]:
        """search_puzzle_path function"""
        fixed = {1: root_character}
        fixed.update(partial_nodes)
        return self.solve_tree_puzzle(fixed, allow_duplicates, domain_nodes=domain_nodes, **kwargs)

    def create_default_exclusion_file(self):
        """create_default_exclusion_file function"""
        output_path = P.cwd() / "default_excluded.txt"
        try:
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(",\n".join(self.characters))
            print(f"デフォルト除外ファイルを作成しました: {output_path}")
        except Exception as e: # pylint: disable=broad-exception-caught
            print(f"ファイル作成中にエラーが発生しました: {e}")

class AnimatedFlowLayout(QLayout):
    """AnimatedFlowLayout Class"""
    def __init__(self, parent=None, margin=-1, h_spacing=-1, v_spacing=-1):
        """__init__ function"""
        super().__init__(parent)
        if margin != -1:
            self.setContentsMargins(margin, margin, margin, margin)
        self._h_spacing = h_spacing
        self._v_spacing = v_spacing
        self._item_list = []

    def addItem(self, item):
        """addItem function"""
        self._item_list.append(item)

    def count(self):
        """count function"""
        return len(self._item_list)

    def itemAt(self, index):
        """itemAt function"""
        return self._item_list[index] if 0 <= index < len(self._item_list) else None

    def takeAt(self, index):
        """takeAt function"""
        return self._item_list.pop(index) if 0 <= index < len(self._item_list) else None

    def clear_items(self):
        """clear_items function"""
        while self.count():
            item = self.takeAt(0)
            if item is None:
                continue
            widget = item.widget()
            if widget:
                widget.deleteLater()

    def expandingDirections(self):
        """expandingDirections function"""
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        """hasHeightForWidth function"""
        return True

    def heightForWidth(self, width):
        """heightForWidth function"""
        return self._do_layout(QRect(0, 0, width, 0), True)

    def setGeometry(self, rect):
        """setGeometry function"""
        super().setGeometry(rect)
        self._do_layout(rect, False)

    def sizeHint(self):
        """sizeHint function"""
        return self.minimumSize()

    def minimumSize(self):
        """minimumSize function"""
        size = QSize()
        for item in self._item_list:
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        size += QSize(margins.left() + margins.right(), margins.top() + margins.bottom())
        return size

    def _do_layout(self, rect, test_only):
        """_do_layout function"""
        x, y = rect.x(), rect.y()
        line_height = 0
        spacing = self._h_spacing if self._h_spacing != -1 else 10
        v_spacing = self._v_spacing if self._v_spacing != -1 else 10
        for item in self._item_list:
            widget = item.widget()
            next_x = x + item.sizeHint().width() + spacing
            if next_x - spacing > rect.right() and line_height > 0:
                x = rect.x()
                y = y + line_height + v_spacing
                next_x = x + item.sizeHint().width() + spacing
                line_height = 0
            if not test_only and widget:
                target_rect = QRect(QPoint(x, y), item.sizeHint())
                if widget.geometry() != target_rect:
                    if not hasattr(widget, "pos_anim"):
                        widget.pos_anim = QPropertyAnimation(widget, b"geometry")
                        widget.pos_anim.setDuration(300)
                        widget.pos_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
                    if widget.pos_anim.endValue() != target_rect:
                        widget.pos_anim.stop()
                        widget.pos_anim.setStartValue(widget.geometry())
                        widget.pos_anim.setEndValue(target_rect)
                        widget.pos_anim.start()
            x = next_x
            line_height = max(line_height, item.sizeHint().height())
        return y + line_height - rect.y()

class ResultGridWidget(QWidget):
    """ResultGridWidget Class"""
    def __init__(self, data_dict, is_thumbnail=True, parent=None):
        """__init__ function"""
        super().__init__(parent)
        grid = QGridLayout(self)
        if not is_thumbnail:
            grid.setContentsMargins(5, 5, 5, 5)
            grid.setSpacing(5)
        else:
            grid.setContentsMargins(2, 2, 2, 2)
            grid.setSpacing(2)
        self.setProperty("is_thumbnail", is_thumbnail)
        for row in range(4):
            for col in range(3):
                if (row, col) in PuzzleStructure.TARGET_CELLS:
                    val = data_dict.get((row, col), "")
                    label = QLabel(val)
                    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                    if val:
                        label.setProperty("is_grid_cell", True)
                    else:
                        label.setProperty("is_grid_cell_empty", True)
                    grid.addWidget(label, row, col)
                else:
                    spacer = QWidget()
                    grid.addWidget(spacer, row, col)

class ClickableBox(QWidget):
    """ClickableBox Class"""
    clicked = Signal(str, object)
    def __init__(self, title, result_data, parent=None):
        """__init__ function"""
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setObjectName("ClickableBox")
        self.title = title
        self.result_data = result_data
        self.setFixedSize(220, 140)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)
        self.title_label = QLabel(title)
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title_label.setObjectName("BoxTitle")
        layout.addWidget(self.title_label)
        self.grid_widget = ResultGridWidget(result_data, is_thumbnail=True)
        layout.addWidget(self.grid_widget)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mouse_press(self, event):
        """mouse_press function"""
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.title, self.result_data)
        super().mouse_press(event)

class LightboxOverlay(QWidget):
    """LightboxOverlay Class"""
    def __init__(self, parent=None):
        """__init__ function"""
        super().__init__(parent)
        self.hide()
        self.opacity_effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.opacity_effect)
        self.anim = QPropertyAnimation(self.opacity_effect, b"opacity")
        self.anim.setDuration(250)
        self.anim.finished.connect(self._on_anim_finished) # pylint: disable=no-member
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.popup_box = QFrame()
        self.popup_box.setFixedSize(500, 400)
        self.popup_box.setObjectName("LightboxPopup")
        self.popup_layout = QVBoxLayout(self.popup_box)
        self.title_label = QLabel("タイトル")
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title_label.setObjectName("PopupTitle")
        self.popup_layout.addWidget(self.title_label)
        self.grid_container = QVBoxLayout()
        self.popup_layout.addLayout(self.grid_container)
        self.close_btn = QPushButton("閉じる")
        self.close_btn.setFixedSize(100, 40)
        self.close_btn.setObjectName("PopupCloseBtn")
        self.close_btn.clicked.connect(self.hide_popup) # pylint: disable=no-member
        self.popup_layout.addWidget(self.close_btn, alignment=Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(self.popup_box)
        self._is_closing = False

    def lpaint(self, _event):
        """lpaint function"""
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 160))

    def mouse_press(self, event):
        """mouse_press function"""
        if not self.popup_box.geometry().contains(event.position().toPoint()):
            self.hide_popup()
        super().mouse_press(event)

    def show_popup(self, title, result_data):
        """show_popup function"""
        self.title_label.setText(f"{title} の詳細")
        while self.grid_container.count():
            item = self.grid_container.take_at(0)
            widget = item.widget() if item else None
            if widget:
                widget.deleteLater()
        large_grid = ResultGridWidget(result_data, is_thumbnail=False)
        self.grid_container.addWidget(large_grid)
        parent_widget = self.parentWidget()
        if parent_widget is not None:
            self.resize(parent_widget.size())
        self.show()
        self.raise_()
        self._is_closing = False
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.start()

    def hide_popup(self):
        """hide_popup function"""
        if self._is_closing:
            return
        self._is_closing = True
        self.anim.setStartValue(1.0)
        self.anim.setEndValue(0.0)
        self.anim.start()

    def _on_anim_finished(self):
        """_on_anim_finished function"""
        if self._is_closing:
            self.hide()

class ToastNotification(QWidget):
    """ToastNotification Class"""
    closing = Signal(QWidget)
    action_clicked = Signal(str)
    def __init__(self, parent, message, duration=3000, actions=None):
        """__init__ function"""
        super().__init__(parent)
        self.duration = duration
        self.current_target_pos = QPoint()
        self.anim = None
        self.timer = None
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setObjectName("ToastNotification")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 10, 15, 10)
        self.label = QLabel(message)
        layout.addWidget(self.label)
        if actions:
            btn_layout = QHBoxLayout()
            btn_layout.setContentsMargins(0, 5, 0, 0)
            btn_layout.addStretch()
            for action_text in actions:
                btn = QPushButton(action_text)
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                btn.clicked.connect( # pylint: disable=no-member
                    lambda checked=False, text=action_text:
                    self._on_action_clicked(text)
                )
                btn_layout.addWidget(btn)
            layout.addLayout(btn_layout)
        self.adjustSize()
        self.hide()

    def _on_action_clicked(self, action_text):
        """_on_action_clicked function"""
        self.action_clicked.emit(action_text)
        self.slide_out()

    def start_auto_close(self):
        """start_auto_close function"""
        if self.duration and self.duration > 0:
            self.timer = QTimer(self)
            self.timer.setSingleShot(True)
            self.timer.timeout.connect(self.slide_out) # pylint: disable=no-member
            self.timer.start(self.duration)

    def slide_in(self, start_pos, target_pos):
        """slide_in function"""
        self.current_target_pos = target_pos
        self.move(start_pos)
        self.show()
        self.raise_()
        self.anim = QPropertyAnimation(self, b"pos")
        self.anim.setDuration(300)
        self.anim.setStartValue(start_pos)
        self.anim.setEndValue(target_pos)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.anim.start()
        if self.duration and self.duration > 0:
            self.timer = QTimer(self)
            self.timer.setSingleShot(True)
            self.timer.timeout.connect(self.slide_out) # pylint: disable=no-member
            self.timer.start(self.duration)

    def move_to(self, new_target_pos):
        """move_to function"""
        self.current_target_pos = new_target_pos
        if self.anim and self.anim.state() == QAbstractAnimation.State.Running:
            self.anim.stop()
        self.anim = QPropertyAnimation(self, b"pos")
        self.anim.setDuration(300)
        self.anim.setStartValue(self.pos())
        self.anim.setEndValue(new_target_pos)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.anim.start()

    def slide_out(self):
        """slide_out function"""
        parent_widget = self.parentWidget()
        if not parent_widget:
            return
        self.closing.emit(self)
        target_pos = QPoint(parent_widget.width() + 10, self.current_target_pos.y())
        if self.anim and self.anim.state() == QAbstractAnimation.State.Running:
            self.anim.stop()
        self.anim = QPropertyAnimation(self, b"pos")
        self.anim.setDuration(300)
        self.anim.setStartValue(self.pos())
        self.anim.setEndValue(target_pos)
        self.anim.setEasingCurve(QEasingCurve.Type.InCubic)
        self.anim.finished.connect(self._on_closed) # pylint: disable=no-member
        self.anim.start()

    def _on_closed(self):
        """_on_closed function"""
        self.hide()
        self.deleteLater()

class ToastManager:
    """ToastManager Class"""
    def __init__(self, parent_widget):
        """__init__ function"""
        self.parent_widget = parent_widget
        self.active_toasts = []
        self.spacing = 10

    def show_toast(self, message, duration=3000, actions=None, callback=None):
        """show_toast function"""
        if duration == 0:
            for t in list(self.active_toasts):
                if "探索を開始しました" in t.label.text():
                    t.slide_out()
        toast = ToastNotification(self.parent_widget, message, duration, actions)
        toast.closing.connect(self.remove_toast)
        if callback:
            toast.action_clicked.connect(callback)
        parent_rect = self.parent_widget.rect()
        target_x, target_y = parent_rect.width() - toast.width() - 20, parent_rect.height() - 20
        for t in self.active_toasts:
            target_y -= (t.height() + self.spacing)
        target_y -= toast.height()
        start_x = parent_rect.width() + 10
        start_pos, target_pos = QPoint(start_x, target_y), QPoint(target_x, target_y)
        self.active_toasts.append(toast)
        toast.slide_in(start_pos, target_pos)
        return toast

    def remove_toast(self, toast):
        """remove_toast function"""
        if toast in self.active_toasts:
            self.active_toasts.remove(toast)
        self.rearrange_toasts()

    def rearrange_toasts(self):
        """rearrange_toasts function"""
        parent_rect = self.parent_widget.rect()
        target_y = parent_rect.height() - 20
        for toast in self.active_toasts:
            target_x = parent_rect.width() - toast.width() - 20
            target_y -= toast.height()
            new_pos = QPoint(target_x, target_y)
            toast.move_to(new_pos)
            target_y -= self.spacing

    def handle_resize(self):
        """handle_resize function"""
        self.rearrange_toasts()

class SearchWorker(QThread):
    """SearchWorker Class"""
    finished_search = Signal(list)
    error_occurred = Signal(str)
    def __init__(
        self,
        searcher,
        root_character,
        partial_nodes,
        allow_duplicates,
        domain_nodes,
        max_per_parent,
        max_results
    ):
        """__init__ function"""
        super().__init__()
        self.searcher = searcher
        self.root_character = root_character
        self.partial_nodes = partial_nodes
        self.allow_duplicates = allow_duplicates
        self.domain_nodes = domain_nodes
        self.max_per_parent = max_per_parent
        self.max_results = max_results

    def run(self):
        """run function"""
        try:
            results = self.searcher.search_puzzle_path(
                self.root_character,
                self.partial_nodes,
                self.allow_duplicates,
                domain_nodes=self.domain_nodes,
                max_per_parent=self.max_per_parent,
                max_results=self.max_results
            )
            self.finished_search.emit(results)
        except Exception as e: # pylint: disable=broad-exception-caught
            self.error_occurred.emit(str(e))

class EmittingStream(QObject):
    """EmittingStream Class"""
    textWritten = Signal(str)

    def __init__(self, parent=None):
        """__init__ function"""
        super().__init__(parent)
        self._buffer = ""

    def write(self, text: str):
        """write function"""
        if not text:
            return

        self._buffer += text
        if '\n' in self._buffer or len(self._buffer) > 200:
            lines = self._buffer.splitlines(keepends=True)
            for line in lines:
                stripped = line.strip()
                if stripped:
                    self.textWritten.emit(stripped)
            self._buffer = lines[-1] if not lines[-1].endswith('\n') else ""

    def flush(self):
        """flush function"""
        if self._buffer.strip():
            self.textWritten.emit(self._buffer.strip())
            self._buffer = ""

class MainWindow(QMainWindow):
    """MainWindow Class"""
    def __init__(self):
        """__init__ function"""
        super().__init__()
        self.setMinimumSize(800, 600)
        self.setWindowTitle("UmaSearch GUI版")
        self.apply_theme()
        QApplication.styleHints().colorSchemeChanged.connect(self.apply_theme)
        self._search_start_toast = None
        self._processing_toast = None
        self._startup_toast_shown = False
        self._search_thread = None
        self._is_processing = False
        self.searcher = None
        self._expand_warned = False
        central_widget = QWidget()
        central_widget.setObjectName("CentralWidget")
        self.setCentralWidget(central_widget)
        outer_grid = QGridLayout(central_widget)
        outer_grid.setContentsMargins(10, 10, 10, 10)
        row1_container = QWidget()
        row1_container.setFixedHeight(120)
        outer_grid.addWidget(row1_container, 0, 0)
        outer_grid.setRowStretch(0, 0)
        row1_grid = QGridLayout(row1_container)
        row1_grid.setContentsMargins(0, 0, 0, 0)
        col1_container = QWidget()
        col1_container.setFixedWidth(560)
        row1_grid.addWidget(col1_container, 0, 0)
        grid_4x3 = QGridLayout(col1_container)
        grid_4x3.setContentsMargins(0, 0, 0, 0)
        grid_4x3.setSpacing(5)
        grid_4x3.setColumnStretch(0, 1)
        grid_4x3.setColumnStretch(1, 1)
        grid_4x3.setColumnStretch(2, 1)
        self.base_characters = ["未選択", "A", "B", "C", "D"]
        self.combo_box_map = {}
        for row in range(4):
            for col in range(3):
                if not PuzzleStructure.is_target_cell(row, col):
                    continue
                cell_widget = QWidget()
                cell_layout = QHBoxLayout(cell_widget)
                cell_layout.setContentsMargins(0, 0, 0, 0)
                cell_layout.setSpacing(2)
                label_text = ["子:", "親:", "祖:"][col]
                label = QLabel(label_text)
                label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                label.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
                cell_layout.addWidget(label)
                combo = QComboBox()
                combo.addItems(self.base_characters)
                combo.setEditable(False)
                self.combo_box_map[(row, col)] = combo
                combo.currentIndexChanged.connect(self.update_submit_button_state) # pylint: disable=no-member
                cell_layout.addWidget(combo)
                if (row, col) != (0, 0):
                    ref_btn = QPushButton()
                    ref_btn.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_DirIcon))
                    ref_btn.setFixedSize(24, 24)
                    ref_btn.clicked.connect(lambda chk=False, c=combo: self.open_file_dialog(c)) # pylint: disable=no-member
                    cell_layout.addWidget(ref_btn)
                grid_4x3.addWidget(cell_widget, row, col)
        toggle_container = QWidget()
        toggle_layout = QHBoxLayout(toggle_container)
        toggle_layout.setContentsMargins(0, 0, 0, 0)
        toggle_layout.setSpacing(2)
        toggle_layout.addStretch()
        toggle_label = QLabel("親祖の重複を許可:")
        toggle_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        toggle_label.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
        toggle_layout.addWidget(toggle_label)
        self.toggle_btn = QPushButton()
        self.toggle_btn.setCheckable(True)
        self.toggle_btn.setObjectName("ToggleBtn")
        toggle_off = "いいえ"
        toggle_on = "はい"
        self.toggle_btn.setText(toggle_off)
        self.toggle_btn.setFixedWidth(self.toggle_btn.sizeHint().width())
        def update_toggle(checked: bool):
            """update_toggle function"""
            self.toggle_btn.setText(toggle_on if checked else toggle_off)
        self.toggle_btn.toggled.connect(update_toggle) # pylint: disable=no-member
        self.toggle_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        toggle_layout.addWidget(self.toggle_btn)
        grid_4x3.addWidget(toggle_container, 1, 0)
        spin_container = QWidget()
        spin_layout = QHBoxLayout(spin_container)
        spin_layout.setContentsMargins(0, 0, 0, 0)
        spin_layout.setSpacing(2)
        spin_layout.addStretch()
        spin_label = QLabel("同一の親ペア数:")
        spin_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        spin_label.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
        spin_layout.addWidget(spin_label)
        self.spin_box = QSpinBox()
        self.spin_box.setRange(1, 10)
        self.spin_box.setToolTip("入力可能範囲: 1 〜 10")
        self.spin_box.setSingleStep(1)
        self.spin_box.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.spin_box.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        spin_layout.addWidget(self.spin_box)
        grid_4x3.addWidget(spin_container, 2, 0)
        reset_btn = QPushButton("すべて未選択に戻す")
        reset_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        reset_btn.clicked.connect(self._reset_all_combos) # pylint: disable=no-member
        grid_4x3.addWidget(reset_btn, 3, 0)
        col2_spacer = QWidget()
        row1_grid.addWidget(col2_spacer, 0, 1)
        col3_container = QWidget()
        col3_container.setFixedWidth(160)
        row1_grid.addWidget(col3_container, 0, 2)
        grid_submit = QGridLayout(col3_container)
        grid_submit.setContentsMargins(0, 0, 0, 0)
        grid_submit.setSpacing(5)
        self.create_excl_btn = QPushButton("除外ファイルの\n新規作成")
        self.create_excl_btn.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self.create_excl_btn.clicked.connect(self.create_default_exclusion_file) # pylint: disable=no-member
        grid_submit.addWidget(self.create_excl_btn, 0, 0, 1, 1)
        expand_container = QWidget()
        expand_layout = QHBoxLayout(expand_container)
        expand_layout.setContentsMargins(0, 0, 0, 0)
        expand_layout.setSpacing(2)
        expand_layout.addStretch()
        expand_label = QLabel("探索拡張:")
        expand_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        expand_layout.addWidget(expand_label)
        self.expand_cb = QCheckBox()
        expand_layout.addWidget(self.expand_cb)
        self.expand_spin = QSpinBox()
        self.expand_spin.setRange(10, 100)
        self.expand_spin.setToolTip("入力可能範囲: 10 〜 100")
        self.expand_spin.setSingleStep(1)
        self.expand_spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.expand_spin.setEnabled(False)
        self.expand_spin.valueChanged.connect(self._update_spin_box_max) # pylint: disable=no-member
        expand_layout.addWidget(self.expand_spin)
        self.expand_cb.toggled.connect(self._on_expand_toggled) # pylint: disable=no-member
        grid_submit.addWidget(expand_container, 1, 0, 1, 1)
        self.submit_btn = QPushButton("探索")
        self.submit_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.submit_btn.setEnabled(False)
        self.submit_btn.clicked.connect(self.on_submit_clicked) # pylint: disable=no-member
        grid_submit.addWidget(self.submit_btn, 2, 0, 2, 1)
        grid_submit.setRowStretch(0, 1)
        grid_submit.setRowStretch(1, 1)
        grid_submit.setRowStretch(2, 1)
        grid_submit.setRowStretch(3, 1)
        row1_grid.setColumnStretch(1, 1)
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        outer_grid.addWidget(self.scroll_area, 1, 0)
        outer_grid.setRowStretch(1, 1)
        self.flow_container = QWidget()
        self.flow_container.setObjectName("FlowContainer")
        self.flow_layout = AnimatedFlowLayout(
            self.flow_container, margin=0, h_spacing=10, v_spacing=10
        )
        self.scroll_area.setWidget(self.flow_container)
        self.lightbox = LightboxOverlay(self)
        self.toast_manager = ToastManager(self)

        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self._show_clamped_toast)
        self._last_clamped_max = None

        self._original_stdout = sys.stdout
        self._original_stderr = sys.stderr
        self.stdout_stream = EmittingStream(self)
        self.stdout_stream.textWritten.connect(self._on_stdout_written)
        sys.stdout = self.stdout_stream
        self.stderr_stream = EmittingStream(self)
        self.stderr_stream.textWritten.connect(self._on_stderr_written)
        sys.stderr = self.stderr_stream
        sys.excepthook = self.handle_exception

    def showEvent(self, event):
        """showEvent function"""
        super().showEvent(event)
        if not self._startup_toast_shown:
            self._startup_toast_shown = True
            QTimer.singleShot(100, self._run_startup_tasks)

    def _on_stdout_written(self, text):
        """_on_stdout_written function"""
        self.toast_manager.show_toast(text, duration=3000)

    def _on_stderr_written(self, text):
        """_on_stderr_written function"""
        self.toast_manager.show_toast(f"エラー: {text}", duration=5000)

    def handle_exception(self, exc_type, exc_value, exc_traceback):
        """handle_exception function"""
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_traceback)
            return
        error_msg = f"{exc_type.__name__}: {exc_value}"
        self._on_stderr_written(error_msg)
        if self._original_stderr:
            traceback.print_exception(
                exc_type, exc_value, exc_traceback, file=self._original_stderr
            )

    def mclose(self, event):
        """mclose function"""
        sys.stdout = getattr(self, '_original_stdout', sys.stdout)
        sys.stderr = getattr(self, '_original_stderr', sys.stderr)
        sys.excepthook = sys.__excepthook__
        super().mclose(event)

    def _reset_all_combos(self):
        """_reset_all_combos function"""
        for combo in self.combo_box_map.values():
            combo.blockSignals(True)
            combo.setCurrentIndex(0)
            while combo.count() > len(self.base_characters):
                combo.removeItem(combo.count() - 1)
            combo.blockSignals(False)
        self.update_submit_button_state()

    def apply_theme(self, color_scheme=None):
        """apply_theme function"""
        if color_scheme is None:
            color_scheme = QApplication.styleHints().colorScheme()
        is_dark = color_scheme == Qt.ColorScheme.Dark
        stylesheet = get_global_stylesheet(is_dark)
        qapp = QApplication.instance()
        if isinstance(qapp, QApplication):
            qapp.setStyleSheet(stylesheet)

    def update_submit_button_state(self, *_args):
        """update_submit_button_state function"""
        for combo in self.combo_box_map.values():
            if combo.property("error"):
                combo.setProperty("error", False)
                combo.style().unpolish(combo)
                combo.style().polish(combo)

        has_error = False
        error_cells = set()
        if self.searcher:
            for group in PuzzleStructure.CHECK_GROUPS:
                char_counts = {}
                for cell in group:
                    combo = self.combo_box_map.get(cell)
                    if not combo:
                        continue
                    text = combo.currentText()
                    data = combo.currentData()
                    if (isinstance(data, list) or text == "未選択" or
                            text not in self.searcher.characters):
                        continue
                    char_counts.setdefault(text, []).append(cell)
                for text, cells in char_counts.items():
                    if len(cells) > 1:
                        has_error = True
                        for cell in cells:
                            error_cells.add(cell)
            for cell in error_cells:
                combo = self.combo_box_map[cell]
                combo.setProperty("error", True)
                combo.style().unpolish(combo)
                combo.style().polish(combo)
        if self._is_processing:
            self.submit_btn.setEnabled(False)
            return
        if self.searcher is None:
            self.submit_btn.setEnabled(False)
            return
        combo_0_0 = self.combo_box_map.get((0, 0))
        if combo_0_0 and combo_0_0.currentText() == "未選択":
            self.submit_btn.setEnabled(False)
            return
        if has_error:
            self.submit_btn.setEnabled(False)
            return
        self.submit_btn.setEnabled(True)

    def open_file_dialog(self, combo_box):
        """open_file_dialog function"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "ファイルを選択", "", "Text Files (*.txt);;All Files (*)",
            options=QFileDialog.Option.DontUseNativeDialog
        )
        if file_path:
            if not self.searcher:
                self.toast_manager.show_toast("初期化が完了していません", duration=3000)
                return
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                raw_chars = [
                    c.strip() for c in content.replace('\n', ',').split(',') if c.strip()
                ]
                valid_chars = [
                    c for c in raw_chars
                    if c in self.searcher.characters and c not in self.searcher.excluded_chars
                ]
                if valid_chars:
                    valid_chars_list = list(set(valid_chars))
                    file_name = os.path.basename(file_path)
                    index = combo_box.findText(file_name)
                    if index == -1:
                        combo_box.addItem(file_name, valid_chars_list)
                        index = combo_box.count() - 1
                    else:
                        combo_box.setItemData(index, valid_chars_list)
                    combo_box.setCurrentIndex(index)
                    self.toast_manager.show_toast(
                        f"{len(valid_chars_list)} 人のキャラクターを読み込みました", duration=3000
                    )
                else:
                    self.toast_manager.show_toast("ファイル内に有効なキャラクターが見つかりませんでした", duration=3000)
            except Exception as e: # pylint: disable=broad-exception-caught
                self.toast_manager.show_toast(f"ファイルの読み込み中にエラーが発生しました: {e}", duration=4000)

    def on_submit_clicked(self):
        """on_submit_clicked function"""
        self._is_processing = True
        self.submit_btn.setText("探索中...")
        self.update_submit_button_state()
        self.flow_layout.clear_items()
        QApplication.processEvents()
        if hasattr(self, '_search_start_toast') and self._search_start_toast is not None:
            if self._search_start_toast in self.toast_manager.active_toasts:
                self.toast_manager.active_toasts.remove(self._search_start_toast)
            self._search_start_toast.slide_out()
            self._search_start_toast = None
        self._search_start_toast = self.toast_manager.show_toast(
            "探索を開始しました...", duration=0, actions=None
        )
        root_combo = self.combo_box_map.get((0, 0))
        if not root_combo:
            return
        root_character = root_combo.currentText()
        partial_nodes = {}
        domain_nodes = {}
        for cell, node_id in PuzzleStructure.NODE_MAPPING.items():
            combo = self.combo_box_map.get(cell)
            if not combo:
                continue
            text = combo.currentText()
            data = combo.currentData()
            if isinstance(data, list):
                domain_nodes[node_id] = data
            elif self.searcher and text in self.searcher.characters:
                partial_nodes[node_id] = text
        allow_duplicates = self.toggle_btn.isChecked()
        max_parents = self.spin_box.value()
        max_res = self.expand_spin.value() if self.expand_cb.isChecked() else 10
        self._search_thread = SearchWorker(
            self.searcher, root_character, partial_nodes,
            allow_duplicates, domain_nodes, max_parents, max_res
        )
        self._search_thread.finished_search.connect(
            lambda res, mr=max_res: self._on_search_finished(res, mr)
        )
        self._search_thread.error_occurred.connect(self._on_search_error)
        self._search_thread.start()

    def _on_search_error(self, message):
        """_on_search_error function"""
        self._is_processing = False
        self.submit_btn.setText("探索")
        self.update_submit_button_state()
        self.toast_manager.show_toast(f"探索中にエラーが発生しました: {message}", duration=5000)

    def _on_search_finished(self, results, max_res):
        """_on_search_finished function"""
        if hasattr(self, '_processing_toast') and self._processing_toast:
            self._processing_toast.slide_out()
            self._processing_toast = None
        self._generate_results_new(results, max_display=max_res)
        if hasattr(self, '_search_start_toast') and self._search_start_toast is not None:
            start_toast = self._search_start_toast
            start_toast.label.setText("探索を終了しました")
            start_toast.duration = 3000
            start_toast.start_auto_close()
            self._search_start_toast = None
        self._is_processing = False
        self.submit_btn.setText("探索")
        self.update_submit_button_state()

    def _generate_results_new(self, results: List[Dict], max_display: int = 10):
        """_generate_results_new function"""
        if not results:
            self.toast_manager.show_toast("有効な結果が見つかりませんでした", duration=3000)
        else:
            for _, tree in enumerate(results[:max_display]):
                assignment = tree['assignment']
                score = tree['score']
                result_data = {
                    (0, 0): assignment[0],
                    (0, 1): assignment[1],
                    (2, 1): assignment[2],
                    (0, 2): assignment[3],
                    (1, 2): assignment[4],
                    (2, 2): assignment[5],
                    (3, 2): assignment[6]
                }
                if score <= 50:
                    symbol = '<b><font color="#FF0000">▲</font></b>'
                elif score <= 150:
                    symbol = '<b><font color="#FF6A00">◉</font></b>'
                else:
                    symbol = '<b><font color="#00FF21">◎</font></b>'
                box = ClickableBox(f"{symbol} : {score}", result_data, self.flow_container)
                box.clicked.connect(self.open_lightbox)
                self.flow_layout.addWidget(box)

    def create_default_exclusion_file(self):
        """create_default_exclusion_file function"""
        if self.searcher:
            self.searcher.create_default_exclusion_file()
        else:
            self.toast_manager.show_toast("初期化が完了していません", duration=3000)

    def open_lightbox(self, title, result_data):
        """open_lightbox function"""
        self.lightbox.show_popup(title, result_data)

    def resizeEvent(self, event):
        """resizeEvent function"""
        self.lightbox.resize(self.size())
        self.toast_manager.handle_resize()
        super().resizeEvent(event)

    def _run_startup_tasks(self):
        """_run_startup_tasks function"""
        self.toast_manager.show_toast("起動処理を開始します...", duration=2000)
        QApplication.processEvents()
        local_file = get_data_dir() / os.path.basename(FILE_PATH)
        sha_file = local_file.with_suffix(local_file.suffix + ".sha")
        is_updated = False
        if not local_file.exists():
            self.toast_manager.show_toast("ローカルにファイルが存在しません \n GitHubから取得します", duration=3000)
            QApplication.processEvents()
            is_updated = update_file(local_file, sha_file, force=True)
        else:
            is_updated = update_file(local_file, sha_file)
        try:
            self.searcher = CompatibilitySearcher(str(local_file))
        except (FileNotFoundError, ValueError, RuntimeError) as e:
            self.toast_manager.show_toast(f"エラー: {e}", duration=5000)
            return
        except Exception as e: # pylint: disable=broad-exception-caught
            self.toast_manager.show_toast(f"エラー: {e}", duration=5000)
            return
        cache_file = _get_cache_file()
        settings = load_settings()
        if is_updated or not cache_file.exists():
            self.toast_manager.show_toast("キャッシュを構築しています...", duration=2000)
            QApplication.processEvents()
            self.searcher.build_and_save_matrix(str(cache_file))
            self.searcher.load_matrix(str(cache_file))
        elif cache_file.exists():
            try:
                self.searcher.load_matrix(str(cache_file))
            except Exception as e: # pylint: disable=broad-exception-caught
                self.toast_manager.show_toast(f"キャッシュの読み込み中にエラーが発生しました: {e}", duration=5000)
                return
        self._finish_startup(settings)

    def _on_expand_toggled(self, checked):
        """_on_expand_toggled function"""
        self.expand_spin.setEnabled(checked)
        if checked and not self._expand_warned:
            self.toast_manager.show_toast("探索拡張を有効にすると、処理に時間がかかる場合があります", duration=5000)
            self._expand_warned = True
        self._update_spin_box_max()

    def _update_spin_box_max(self, *_args):
        """_update_spin_box_max function"""
        if self.expand_cb.isChecked():
            new_max = self.expand_spin.value()
        else:
            new_max = 10

        old_val = self.spin_box.value()
        self.spin_box.setMaximum(new_max)
        self.spin_box.setToolTip(f"入力可能範囲: 1 〜 {new_max}")

        if old_val > new_max:
            self._last_clamped_max = new_max
            self._toast_timer.start(500)

    def _show_clamped_toast(self):
        """_show_clamped_toast function"""
        if self._last_clamped_max is not None:
            self.toast_manager.show_toast(f"値が上限値{self._last_clamped_max}に変更されました", duration=3000)
            self._last_clamped_max = None

    def _update_combo_boxes(self):
        """_update_combo_boxes function"""
        if self.searcher:
            self.base_characters = ["未選択"] + self.searcher.get_available_characters()
            for (_, _), combo in self.combo_box_map.items():
                current_text = combo.currentText()
                combo.blockSignals(True)
                combo.clear()
                combo.addItems(self.base_characters)
                if current_text in self.base_characters:
                    combo.setCurrentText(current_text)
                combo.blockSignals(False)
            self.update_submit_button_state()

    def _finish_startup(self, settings):
        """_finish_startup function"""
        self._update_combo_boxes()
        last_exclude_path = settings.get("last_exclude_path")
        if last_exclude_path and P(last_exclude_path).exists():
            def handle_action(action):
                """handle_action function"""
                if action == "はい":
                    if self.searcher and self.searcher.load_excluded_characters(last_exclude_path):
                        save_settings({"last_exclude_path": self.searcher.last_exclude_file_path})
                        self._update_combo_boxes()
                else:
                    self._prompt_exclude_file()
            self.toast_manager.show_toast(
                f"前回使用した除外ファイルを読み込みますか？\n[{last_exclude_path}]",
                duration=0,
                actions=["はい", "いいえ"],
                callback=handle_action
            )
        else:
            self._prompt_exclude_file()

    def _prompt_exclude_file(self):
        """_prompt_exclude_file function"""
        def handle_action(action):
            """handle_action function"""
            if action == "ファイルを選択":
                file_path, _ = QFileDialog.getOpenFileName(
                    self, "除外ファイルを選択", "", "Text Files (*.txt);;All Files (*)",
                    options=QFileDialog.Option.DontUseNativeDialog
                )
                if file_path:
                    if self.searcher and self.searcher.load_excluded_characters(file_path):
                        save_settings({"last_exclude_path": self.searcher.last_exclude_file_path})
                        self._update_combo_boxes()
                    else:
                        self.toast_manager.show_toast("除外ファイルの読み込みに失敗しました", duration=3000)
        self.toast_manager.show_toast(
            "除外キャラクターファイル(TXT)を指定しますか？ (任意)",
            duration=0,
            actions=["ファイルを選択", "スキップ"],
            callback=handle_action
        )

if __name__ == "__main__":
    app = QApplication(sys.argv)

    is_reset = IS_RESET
    is_delete = IS_DELETE

    if is_reset or is_delete:
        data_dir = get_data_dir()
        if data_dir.exists() and data_dir.is_dir():
            safe_files = {
                "settings.json",
                "matrix_cache.bin",
                os.path.basename(FILE_PATH),
                os.path.basename(FILE_PATH) + ".sha"
            }
            # 安全装置: ホワイトリストに含まれるファイルのみ削除
            for f in data_dir.iterdir():
                if f.is_file() and f.name in safe_files:
                    try:
                        f.unlink()
                    except Exception as e: # pylint: disable=broad-exception-caught
                        print(f"Failed to delete {f.name}: {e}")
        else:
            msg = QMessageBox()
            msg.setWindowTitle("処理結果")
            msg.setText("データフォルダが見つかりませんでした")
            msg.exec()
            sys.exit(1)

        if is_delete:
            delete_success = False
            if data_dir.exists() and data_dir.is_dir():
                try:
                    os.rmdir(data_dir)
                    delete_success = True
                except OSError:
                    pass

            msg = QMessageBox()
            msg.setWindowTitle("処理結果")
            if delete_success:
                msg.setText("データフォルダの削除が完了しました")
            else:
                msg.setText(f"データフォルダの削除に失敗しました\n手動で以下のフォルダを削除する必要があります\n\n{data_dir}")
            msg.exec()
            if not delete_success:
                abs_path = os.path.abspath(data_dir)
                if sys.platform == 'win32':
                    subprocess.run(['explorer', abs_path])
                elif sys.platform == 'darwin':
                    subprocess.run(['open', abs_path])
                else:
                    subprocess.run(['xdg-open', abs_path])
                sys.exit(1)
            sys.exit(0)
        msg = QMessageBox()
        msg.setWindowTitle("処理結果")
        msg.setText("データフォルダのリセットが完了しました\n\n起動します")
        msg.exec()

    window = MainWindow()
    window.show()
    sys.exit(app.exec())
