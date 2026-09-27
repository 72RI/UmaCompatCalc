# pylint: disable=invalid-name,wrong-import-position,no-name-in-module,too-many-instance-attributes,too-many-locals,too-many-statements,broad-exception-caught
"""
UmaSearch - G1確定レース登録GUIツール
ウマ娘が通常育成目標で確定出走するG1レースの集合一覧を作成・登録するためのGUIスクリプト。
"""

import os
import sys
import re
import ast
import shutil
from pathlib import Path
from typing import Dict, List, Set, Optional

# プロジェクトルートを sys.path に追加して各モジュールを利用可能にする
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QGridLayout, QTabWidget, QScrollArea, QLabel, QPushButton,
    QComboBox, QCheckBox, QFrame, QMessageBox, QCompleter
)

from core.constants import FILE_PATH
from core.storage import get_data_dir, update_file
from core.searcher import CompatibilitySearcher
from core.race_data import RaceDatabase
from gui.theme import THEME_PALETTE, get_global_stylesheet


# ==============================================================================
# データ読み込み・更新ユーティリティ
# ==============================================================================

def load_race_schedule(file_path: Path) -> Dict[str, Dict[str, List[str]]]:
    """
    parts/racelists.txt をパースして級・時期・レース一覧の階層辞書を返す。
    構造: {級名: {時期名: [レース名, ...]}}
    """
    if not file_path.exists():
        raise FileNotFoundError(f"レース一覧ファイルが見つかりません: {file_path}")

    schedule: Dict[str, Dict[str, List[str]]] = {}
    current_grade: Optional[str] = None
    current_period: Optional[str] = None

    with open(file_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue

            # 級の検出: ジュニア級{ など
            grade_match = re.match(r"^(\w+級)\s*\{", line)
            if grade_match:
                current_grade = grade_match.group(1)
                schedule[current_grade] = {}
                continue

            # 時期の検出: 12月前半{ など
            period_match = re.match(r"^(\d+月[前後]半)\s*\{", line)
            if period_match and current_grade:
                current_period = period_match.group(1)
                schedule[current_grade][current_period] = []
                continue

            # レース名の抽出: "レース名"
            if current_grade and current_period:
                races = re.findall(r'"([^"]+)"', line)
                if races:
                    schedule[current_grade][current_period].extend(races)

            # 閉じ括弧 }
            if line.startswith("}"):
                if current_period is not None:
                    current_period = None
                elif current_grade is not None:
                    current_grade = None

    return schedule


def get_all_character_list() -> List[str]:
    """
    ローカルまたはGitHubから Source.kt を同期し、全ウマ娘のリストを取得する。
    """
    local_file = get_data_dir() / os.path.basename(FILE_PATH)
    sha_file = local_file.with_suffix(local_file.suffix + ".sha")

    if not local_file.exists():
        update_file(local_file, sha_file, force=True)
    else:
        update_file(local_file, sha_file)

    if not local_file.exists():
        raise FileNotFoundError(f"キャラクター定義ファイルが見つかりません: {local_file}")

    searcher = CompatibilitySearcher(str(local_file))
    return searcher.characters


def save_race_data_to_file(
    race_data_path: Path,
    updated_dict: Dict[str, Set[str]]
) -> None:
    """
    core/race_data.py の DEFAULT_G1_RACES 定義部分を上書き保存する。
    安全のため、.bak バックアップを作成し、ast.parse による構文チェックを行う。
    """
    if not race_data_path.exists():
        raise FileNotFoundError(f"race_data.py が見つかりません: {race_data_path}")

    # バックアップを作成
    bak_path = race_data_path.with_suffix(".py.bak")
    shutil.copy2(race_data_path, bak_path)

    # DEFAULT_G1_RACES コードブロックを生成
    lines: List[str] = ["    DEFAULT_G1_RACES: Dict[str, FrozenSet[str]] = {"]
    for char_name, races in updated_dict.items():
        race_list = sorted(list(races))
        if not race_list:
            lines.append(f'        "{char_name}": frozenset(),')
        else:
            # 1行に最大4レースずつ並べて読みやすく整形
            race_chunks: List[str] = []
            for i in range(0, len(race_list), 4):
                chunk = [f'"{r}"' for r in race_list[i : i + 4]]
                race_chunks.append(", ".join(chunk))
            joined = ",\n            ".join(race_chunks)
            lines.append(
                f'        "{char_name}": frozenset({{\n            {joined}\n        }}),'
            )
    lines.append("    }")
    new_block = "\n".join(lines)

    # 既存コードの置換
    with open(race_data_path, "r", encoding="utf-8") as f:
        content = f.read()

    pattern = re.compile(
        r"    DEFAULT_G1_RACES: Dict\[str, FrozenSet\[str\]\] = \{[\s\S]*?\n    \}",
        re.MULTILINE
    )
    if not pattern.search(content):
        raise ValueError("DEFAULT_G1_RACES の定義ブロックが見つかりませんでした。")

    new_content = pattern.sub(new_block, content, count=1)

    # 構文チェック
    try:
        ast.parse(new_content)
    except SyntaxError as e:
        raise ValueError(f"生成されたコードに構文エラーがあります: {e}") from e

    # 書き込み
    with open(race_data_path, "w", encoding="utf-8") as f:
        f.write(new_content)


# ==============================================================================
# UI コンポーネント
# ==============================================================================

class PeriodRaceCard(QFrame):
    """時期ごとのレース選択カード（同時開催レースの排他制御・グレーアウト対応）"""
    selectionChanged = Signal()

    def __init__(self, period_name: str, races: List[str], parent=None):
        super().__init__(parent)
        self.period_name = period_name
        self.races = races
        self.checkboxes: List[QCheckBox] = []
        self._init_ui()

    def _init_ui(self):
        self.setObjectName("PeriodRaceCard")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(6)

        # 時期タイトル
        title_label = QLabel(self.period_name)
        title_label.setObjectName("PeriodTitle")
        title_label.setStyleSheet("font-weight: bold; font-size: 13px;")
        layout.addWidget(title_label)

        # レースごとのチェックボックス
        for race in self.races:
            cb = QCheckBox(race)
            cb.setStyleSheet(
                "QCheckBox { background: transparent; border: none; "
                "padding: 2px 0px; font-size: 12px; }"
            )
            cb.toggled.connect(self._on_checkbox_toggled)
            self.checkboxes.append(cb)
            layout.addWidget(cb)

    def _on_checkbox_toggled(self, _checked: bool):
        # 排他制御: 複数レース開催時、1つ選択されたら他の未選択レースをグレーアウト
        if len(self.checkboxes) > 1:
            checked_boxes = [cb for cb in self.checkboxes if cb.isChecked()]
            if checked_boxes:
                for cb in self.checkboxes:
                    if not cb.isChecked():
                        cb.setEnabled(False)
            else:
                for cb in self.checkboxes:
                    cb.setEnabled(True)

        self.selectionChanged.emit()

    def clear_selection(self):
        """選択を解除し、グレーアウトを解除する"""
        for cb in self.checkboxes:
            cb.blockSignals(True)
            cb.setChecked(False)
            cb.setEnabled(True)
            cb.blockSignals(False)
        self.selectionChanged.emit()

    def get_selected_races(self) -> List[str]:
        """現在チェックされているレース名を取得"""
        return [cb.text() for cb in self.checkboxes if cb.isChecked()]


class GradeTabWidget(QWidget):
    """1つの級（ジュニア級・クラシック級・シニア級）のタブ内コンテンツ"""
    selectionChanged = Signal()

    def __init__(self, grade_name: str, periods_data: Dict[str, List[str]], parent=None):
        super().__init__(parent)
        self.grade_name = grade_name
        self.periods_data = periods_data
        self.cards: List[PeriodRaceCard] = []
        self._init_ui()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setObjectName("TabScrollArea")

        container = QWidget()
        container.setObjectName("TabContainer")
        grid_layout = QGridLayout(container)
        grid_layout.setContentsMargins(12, 12, 12, 12)
        grid_layout.setSpacing(10)

        # 2列グリッドで時期カードを配置
        period_items = list(self.periods_data.items())
        for idx, (period_name, races) in enumerate(period_items):
            card = PeriodRaceCard(period_name, races, container)
            card.selectionChanged.connect(self.selectionChanged.emit)
            self.cards.append(card)

            row = idx // 2
            col = idx % 2
            grid_layout.addWidget(card, row, col)

        grid_layout.setColumnStretch(0, 1)
        grid_layout.setColumnStretch(1, 1)
        grid_layout.setRowStretch((len(period_items) + 1) // 2, 1)

        scroll_area.setWidget(container)
        main_layout.addWidget(scroll_area)

    def clear_all(self):
        """全カードの選択をクリア"""
        for card in self.cards:
            card.clear_selection()

    def get_selected_races(self) -> List[str]:
        """この級で選択された全レース名を取得"""
        races: List[str] = []
        for card in self.cards:
            races.extend(card.get_selected_races())
        return races


# ==============================================================================
# メインウィンドウ
# ==============================================================================

class G1RaceEditorWindow(QMainWindow):
    """確定G1レース登録 GUI メインウィンドウ"""

    def __init__(
        self,
        all_characters: List[str],
        race_schedule: Dict[str, Dict[str, List[str]]],
        race_data_path: Path
    ):
        super().__init__()
        self.all_characters = all_characters
        self.race_schedule = race_schedule
        self.race_data_path = race_data_path

        # 現在の DEFAULT_G1_RACES をメモリに複製
        self.current_g1_races: Dict[str, Set[str]] = {
            char: set(races) for char, races in RaceDatabase.DEFAULT_G1_RACES.items()
        }

        # 差集合の算出 (未登録キャラクター)
        self.remaining_characters: List[str] = [
            c for c in self.all_characters if c not in self.current_g1_races
        ]

        self.setWindowTitle("確定G1レース登録ツール - UmaSearch")
        self.resize(880, 720)
        self.setMinimumSize(750, 580)

        self.tab_widgets: Dict[str, GradeTabWidget] = {}
        self._init_ui()
        self.apply_theme()
        QApplication.styleHints().colorSchemeChanged.connect(self.apply_theme)

        # 初期選択とサマリーの反映
        self._update_progress_display()
        self.update_summary()

    def _init_ui(self):
        central_widget = QWidget()
        central_widget.setObjectName("CentralWidget")
        self.setCentralWidget(central_widget)

        root_layout = QVBoxLayout(central_widget)
        root_layout.setContentsMargins(14, 14, 14, 14)
        root_layout.setSpacing(10)

        # 1. 最上部ヘッダー（キャラクター選択・進捗・操作ボタン）
        header_card = QFrame()
        header_card.setObjectName("HeaderCard")
        header_layout = QHBoxLayout(header_card)
        header_layout.setContentsMargins(12, 10, 12, 10)
        header_layout.setSpacing(10)

        chara_label = QLabel("対象ウマ娘:")
        chara_label.setStyleSheet("font-weight: bold; font-size: 13px;")
        header_layout.addWidget(chara_label)

        self.chara_combo = QComboBox()
        self.chara_combo.setMinimumWidth(220)
        self.chara_combo.setEditable(True)
        self.chara_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.chara_combo.addItems(self.remaining_characters)

        completer = QCompleter(self.remaining_characters, self.chara_combo)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self.chara_combo.setCompleter(completer)
        self.chara_combo.currentIndexChanged.connect(self._on_character_changed)
        header_layout.addWidget(self.chara_combo)

        self.progress_badge = QLabel()
        self.progress_badge.setObjectName("ProgressBadge")
        self.progress_badge.setStyleSheet(
            "padding: 4px 8px; border-radius: 4px; font-weight: bold; font-size: 11px;"
        )
        header_layout.addWidget(self.progress_badge)

        header_layout.addStretch()

        self.clear_btn = QPushButton("選択クリア")
        self.clear_btn.setToolTip("現在のキャラクターの選択をすべて解除します")
        self.clear_btn.clicked.connect(self.clear_all_tabs)
        header_layout.addWidget(self.clear_btn)

        self.skip_btn = QPushButton("スキップ")
        self.skip_btn.setToolTip("保存せずに次のキャラクターへ進みます")
        self.skip_btn.clicked.connect(self.on_skip_clicked)
        header_layout.addWidget(self.skip_btn)

        self.save_btn = QPushButton("保存して次へ")
        self.save_btn.setObjectName("SaveBtn")
        self.save_btn.setStyleSheet(
            "QPushButton#SaveBtn { font-weight: bold; padding: 6px 16px; "
            "background-color: #00838f; color: #ffffff; border-radius: 4px; }\n"
            "QPushButton#SaveBtn:hover { background-color: #0097a7; }"
        )
        self.save_btn.setToolTip(
            "選択内容を race_data.py に保存して次のウマ娘へ進みます (Ctrl + Enter)"
        )
        self.save_btn.clicked.connect(self.on_save_and_next)
        header_layout.addWidget(self.save_btn)

        root_layout.addWidget(header_card)

        # 2. 中央タブエリア（ジュニア級・クラシック級・シニア級）
        self.tab_widget = QTabWidget()
        self.tab_widget.setObjectName("GradeTabWidget")

        tab_order = ["ジュニア級", "クラシック級", "シニア級"]
        for grade_name in tab_order:
            if grade_name in self.race_schedule:
                tab_content = GradeTabWidget(
                    grade_name, self.race_schedule[grade_name], self.tab_widget
                )
                tab_content.selectionChanged.connect(self.update_summary)
                self.tab_widgets[grade_name] = tab_content
                self.tab_widget.addTab(tab_content, grade_name)

        root_layout.addWidget(self.tab_widget, stretch=1)

        # 3. 最下部フッター（リアルタイムサマリー表示 & 操作案内）
        footer_card = QFrame()
        footer_card.setObjectName("FooterCard")
        footer_layout = QVBoxLayout(footer_card)
        footer_layout.setContentsMargins(12, 8, 12, 8)
        footer_layout.setSpacing(4)

        summary_header_layout = QHBoxLayout()
        self.summary_title = QLabel("選択中の確定G1レース (集合・set):")
        self.summary_title.setStyleSheet("font-weight: bold; font-size: 12px;")
        summary_header_layout.addWidget(self.summary_title)

        self.race_count_badge = QLabel("0 レース")
        self.race_count_badge.setStyleSheet(
            "font-weight: bold; color: #0097a7; font-size: 12px;"
        )
        summary_header_layout.addWidget(self.race_count_badge)

        summary_header_layout.addStretch()

        shortcut_hint = QLabel("ショートカット: [Ctrl+Enter] 保存して次へ / [Ctrl+1~3] タブ切替")
        shortcut_hint.setStyleSheet("font-size: 11px; opacity: 0.7;")
        summary_header_layout.addWidget(shortcut_hint)

        footer_layout.addLayout(summary_header_layout)

        self.summary_content = QLabel("未選択")
        self.summary_content.setWordWrap(True)
        self.summary_content.setStyleSheet("font-size: 12px; padding: 2px 0px;")
        footer_layout.addWidget(self.summary_content)

        root_layout.addWidget(footer_card)

        # ショートカット設定
        self.save_shortcut = QShortcut(QKeySequence("Ctrl+Return"), self)
        self.save_shortcut.activated.connect(self.on_save_and_next)
        self.save_shortcut2 = QShortcut(QKeySequence("Ctrl+Enter"), self)
        self.save_shortcut2.activated.connect(self.on_save_and_next)

        for i in range(min(3, self.tab_widget.count())):
            shortcut = QShortcut(QKeySequence(f"Ctrl+{i+1}"), self)
            shortcut.activated.connect(
                lambda idx=i: self.tab_widget.setCurrentIndex(idx)
            )

    def apply_theme(self, color_scheme=None):
        """UIテーマの適用"""
        if color_scheme is None:
            color_scheme = QApplication.styleHints().colorScheme()
        is_dark = color_scheme == Qt.ColorScheme.Dark
        base_style = get_global_stylesheet(is_dark)

        p = THEME_PALETTE["dark" if is_dark else "light"]
        custom_style = f"""
            {base_style}
            #HeaderCard, #FooterCard {{
                background-color: {p["bg_box"]};
                border: 1px solid {p["border_box"]};
                border-radius: 8px;
            }}
            #PeriodRaceCard {{
                background-color: {p["bg_box"]};
                border: 1px solid {p["border_box"]};
                border-radius: 6px;
            }}
            #PeriodTitle {{
                color: {p["text_main"]};
            }}
            #ProgressBadge {{
                background-color: {p["bg_box_hover"]};
                color: {p["text_main"]};
                border: 1px solid {p["border_box"]};
            }}
            QTabWidget::pane {{
                border: 1px solid {p["border_box"]};
                border-radius: 6px;
                background-color: {p["bg_box"]};
            }}
            QTabBar::tab {{
                background-color: {p["bg_input"]};
                color: {p["text_main"]};
                border: 1px solid {p["border_box"]};
                border-bottom: none;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
                padding: 7px 22px;
                margin-right: 4px;
                font-weight: bold;
            }}
            QTabBar::tab:selected {{
                background-color: {p["bg_box"]};
                border-bottom: 2px solid #0097a7;
            }}
            QTabBar::tab:hover {{
                background-color: {p["bg_input_hover"]};
            }}
        """
        self.setStyleSheet(custom_style)

    def _update_progress_display(self):
        """進捗状況の表示を更新"""
        total = len(self.all_characters)
        registered = len(self.current_g1_races)
        remaining = len(self.remaining_characters)
        self.progress_badge.setText(
            f"未登録: {remaining} 人 / 登録済: {registered} / 全 {total} 人"
        )

    def get_currently_selected_races_set(self) -> Set[str]:
        """全タブから選択されたレース名を抽出して集合(set)として返す（同名レースは自動集約）"""
        all_selected: Set[str] = set()
        for tab in self.tab_widgets.values():
            all_selected.update(tab.get_selected_races())
        return all_selected

    def update_summary(self):
        """最下部の選択レース一覧（集合）を更新"""
        selected_set = self.get_currently_selected_races_set()
        count = len(selected_set)
        self.race_count_badge.setText(f"{count} レース")

        if not selected_set:
            self.summary_content.setText("（出走G1レースなし）")
            self.summary_content.setStyleSheet(
                "font-size: 12px; color: #888888; font-style: italic;"
            )
        else:
            sorted_races = sorted(list(selected_set))
            self.summary_content.setText(" / ".join(sorted_races))
            self.summary_content.setStyleSheet("font-size: 12px; font-weight: bold;")

    def clear_all_tabs(self):
        """全タブのチェックボックスを全解除"""
        for tab in self.tab_widgets.values():
            tab.clear_all()
        self.update_summary()

    def _on_character_changed(self, _index: int):
        """キャラクターが切り替えられたとき"""
        self.clear_all_tabs()
        self.tab_widget.setCurrentIndex(0)

    def on_skip_clicked(self):
        """保存せずに次のキャラクターへ進む"""
        current_idx = self.chara_combo.currentIndex()
        if current_idx < self.chara_combo.count() - 1:
            self.chara_combo.setCurrentIndex(current_idx + 1)
        else:
            self.chara_combo.setCurrentIndex(0)

    def on_save_and_next(self):
        """現在の選択内容を確定し、race_data.py に保存して次のウマ娘へ進む"""
        current_char = self.chara_combo.currentText().strip()
        if not current_char:
            QMessageBox.warning(self, "警告", "ウマ娘が選択されていません。")
            return

        selected_races = self.get_currently_selected_races_set()

        # 出走G1なし（空集合）の確認
        if not selected_races:
            reply = QMessageBox.question(
                self,
                "確定G1レースなしの確認",
                f"「{current_char}」には確定出走G1レースが1つも選択されていません。\n"
                "出走G1なし（空集合）として登録しますか？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

        # メモリ辞書を更新
        self.current_g1_races[current_char] = selected_races

        # ファイルへ保存
        try:
            save_race_data_to_file(self.race_data_path, self.current_g1_races)
        except Exception as e:
            QMessageBox.critical(self, "保存エラー", f"race_data.py の保存に失敗しました:\n{e}")
            return

        # 登録完了したキャラクターをリストから除外
        if current_char in self.remaining_characters:
            self.remaining_characters.remove(current_char)

        # コンボボックスから除外
        combo_idx = self.chara_combo.findText(current_char)
        if combo_idx != -1:
            self.chara_combo.blockSignals(True)
            self.chara_combo.removeItem(combo_idx)
            self.chara_combo.blockSignals(False)

        # 全件完了の判定
        if not self.remaining_characters:
            self._update_progress_display()
            self.clear_all_tabs()
            QMessageBox.information(
                self,
                "登録完了",
                "すべてのキャラクターの確定G1レース登録が完了しました！\n"
                "GUIを終了します。"
            )
            self.close()
            return

        # 次のキャラクターへ
        self._update_progress_display()
        self.clear_all_tabs()
        self.tab_widget.setCurrentIndex(0)


# ==============================================================================
# エントリーポイント
# ==============================================================================

def main():
    """アプリケーションのエントリーポイント"""
    app = QApplication(sys.argv)

    # 1. レース一覧のパース (parts/racelists.txt)
    racelists_path = PROJECT_ROOT / "parts" / "racelists.txt"
    try:
        race_schedule = load_race_schedule(racelists_path)
    except Exception as e:
        QMessageBox.critical(None, "エラー", f"レース一覧の読み込みに失敗しました:\n{e}")
        sys.exit(1)

    # 2. キャラクター一覧の取得 (Source.kt / CompatibilitySearcher)
    try:
        all_characters = get_all_character_list()
    except Exception as e:
        QMessageBox.critical(None, "エラー", f"キャラクターデータの取得に失敗しました:\n{e}")
        sys.exit(1)

    # 3. 差集合の判定 (未登録キャラクターの有無)
    race_data_path = PROJECT_ROOT / "core" / "race_data.py"
    registered_characters = set(RaceDatabase.DEFAULT_G1_RACES.keys())
    diff_characters = [c for c in all_characters if c not in registered_characters]

    if not diff_characters:
        QMessageBox.information(
            None,
            "登録完了",
            "すべてのキャラクターの確定G1レースが既に登録されています。\n"
            "対象となる未登録のウマ娘はいません。"
        )
        sys.exit(0)

    # 4. GUIメインウィンドウの起動
    window = G1RaceEditorWindow(
        all_characters=all_characters,
        race_schedule=race_schedule,
        race_data_path=race_data_path
    )
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
