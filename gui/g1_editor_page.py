"""G1 Race Editor Page integrated into the UmaSearch QStackedWidget."""

from pathlib import Path
from typing import Dict, List, Optional, Set

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QTabWidget, QScrollArea, QLabel, QPushButton,
    QComboBox, QCheckBox, QFrame, QMessageBox, QCompleter
)

from core.race_data import (
    RaceDatabase, load_race_schedule, save_race_data_to_file,
    get_race_data_file_path
)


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

        title_label = QLabel(self.period_name)
        title_label.setObjectName("PeriodTitle")
        title_label.setStyleSheet("font-weight: bold; font-size: 13px;")
        layout.addWidget(title_label)

        for race in self.races:
            cb = QCheckBox(race)
            cb.setStyleSheet(
                "QCheckBox { background: transparent; border: none; "
                "padding: 2px 0px; font-size: 12px; }"
            )
            cb.toggled.connect(self._on_checkbox_toggled)
            self.checkboxes.append(cb)
            layout.addWidget(cb)

    def _update_exclusive_state(self):
        """同時開催レースの排他グレーアウト状態を更新する"""
        if len(self.checkboxes) > 1:
            checked_boxes = [cb for cb in self.checkboxes if cb.isChecked()]
            if checked_boxes:
                for cb in self.checkboxes:
                    cb.setEnabled(cb.isChecked())
            else:
                for cb in self.checkboxes:
                    cb.setEnabled(True)

    def _on_checkbox_toggled(self, _checked: bool):
        self._update_exclusive_state()
        self.selectionChanged.emit()

    def clear_selection(self):
        """選択を解除し、グレーアウトを解除する"""
        for cb in self.checkboxes:
            cb.blockSignals(True)
            cb.setChecked(False)
            cb.setEnabled(True)
            cb.blockSignals(False)
        self.selectionChanged.emit()

    def set_selected_races(self, target_races: Set[str]):
        """指定されたレース集合にチェック状態を合わせる"""
        for cb in self.checkboxes:
            cb.blockSignals(True)
            cb.setChecked(cb.text() in target_races)
            cb.setEnabled(True)
            cb.blockSignals(False)
        self._update_exclusive_state()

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

    def set_selected_races(self, target_races: Set[str]):
        """この級内の全カードに選択状態を反映"""
        for card in self.cards:
            card.set_selected_races(target_races)

    def get_selected_races(self) -> List[str]:
        """この級で選択された全レース名を取得"""
        races: List[str] = []
        for card in self.cards:
            races.extend(card.get_selected_races())
        return races


class G1RaceEditorPage(QWidget):
    """
    QStackedWidget 内に配置される確定G1レース編集ページ。
    編集保存時は core/race_data.py のみを更新し、探索画面への切替時に一括リロードされる。
    """
    backRequested = Signal()
    toastRequested = Signal(str, int)

    def __init__(
        self,
        all_characters: Optional[List[str]] = None,
        race_schedule: Optional[Dict[str, Dict[str, List[str]]]] = None,
        race_data_path: Optional[Path] = None,
        parent=None
    ):
        super().__init__(parent)
        self.all_characters: List[str] = list(all_characters) if all_characters else []
        self.race_schedule = race_schedule if race_schedule is not None else load_race_schedule()
        self.race_data_path = race_data_path if race_data_path is not None else get_race_data_file_path()

        self.current_g1_races: Dict[str, Set[str]] = {
            char: set(races) for char, races in RaceDatabase.DEFAULT_G1_RACES.items()
        }
        self.remaining_characters: List[str] = []
        self.tab_widgets: Dict[str, GradeTabWidget] = {}

        self._init_ui()
        if self.all_characters:
            self.refresh_data(self.all_characters)

    def _init_ui(self):
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(4, 4, 4, 4)
        root_layout.setSpacing(10)

        # 1. 最上部ヘッダー（戻るボタン・キャラクター選択・表示フィルタ・進捗・操作ボタン）
        header_card = QFrame()
        header_card.setObjectName("HeaderCard")
        header_layout = QHBoxLayout(header_card)
        header_layout.setContentsMargins(12, 10, 12, 10)
        header_layout.setSpacing(8)

        self.back_btn = QPushButton("← 探索画面へ戻る")
        self.back_btn.setToolTip("継承探索画面へ戻ります（変更内容は自動的にリロードされます）")
        self.back_btn.clicked.connect(self.backRequested.emit)
        header_layout.addWidget(self.back_btn)

        chara_label = QLabel("対象:")
        chara_label.setStyleSheet("font-weight: bold; font-size: 13px;")
        header_layout.addWidget(chara_label)

        self.chara_combo = QComboBox()
        self.chara_combo.setMinimumWidth(200)
        self.chara_combo.setEditable(True)
        self.chara_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.chara_combo.currentIndexChanged.connect(self._on_character_changed)
        header_layout.addWidget(self.chara_combo)

        self.unregistered_only_cb = QCheckBox("未登録のみ")
        self.unregistered_only_cb.setToolTip(
            "チェックを外すと登録済みのウマ娘も含めて全キャラクターを再編集できます"
        )
        self.unregistered_only_cb.setChecked(True)
        self.unregistered_only_cb.toggled.connect(self._rebuild_character_combo)
        header_layout.addWidget(self.unregistered_only_cb)

        self.progress_badge = QLabel()
        self.progress_badge.setObjectName("ProgressBadge")
        header_layout.addWidget(self.progress_badge)

        header_layout.addStretch()

        self.clear_btn = QPushButton("選択クリア")
        self.clear_btn.setToolTip("現在のキャラクターの選択をすべて解除します")
        self.clear_btn.clicked.connect(self.clear_all_tabs)
        header_layout.addWidget(self.clear_btn)

        self.skip_btn = QPushButton("次へスキップ")
        self.skip_btn.setToolTip("保存せずに次のキャラクターへ進みます")
        self.skip_btn.clicked.connect(self.on_skip_clicked)
        header_layout.addWidget(self.skip_btn)

        self.save_btn = QPushButton("保存して次へ")
        self.save_btn.setObjectName("SaveBtn")
        self.save_btn.setStyleSheet(
            "QPushButton#SaveBtn { font-weight: bold; padding: 6px 14px; "
            "background-color: #00838f; color: #ffffff; border-radius: 4px; }\n"
            "QPushButton#SaveBtn:hover { background-color: #0097a7; }"
        )
        self.save_btn.setToolTip(
            "選択内容を core/race_data.py に保存して次のウマ娘へ進みます (Ctrl + Enter)"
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

        shortcut_hint = QLabel("ショートカット: [Ctrl+Enter] 保存して次へ / [Ctrl+1~3] 級タブ切替")
        shortcut_hint.setStyleSheet("font-size: 11px; opacity: 0.7;")
        summary_header_layout.addWidget(shortcut_hint)

        footer_layout.addLayout(summary_header_layout)

        self.summary_content = QLabel("未選択")
        self.summary_content.setWordWrap(True)
        self.summary_content.setStyleSheet("font-size: 12px; padding: 2px 0px;")
        footer_layout.addWidget(self.summary_content)

        root_layout.addWidget(footer_card)

        # ショートカット設定（このページが表示されている時のみ有効）
        self.save_shortcut = QShortcut(QKeySequence("Ctrl+Return"), self)
        self.save_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.save_shortcut.activated.connect(self.on_save_and_next)

        self.save_shortcut2 = QShortcut(QKeySequence("Ctrl+Enter"), self)
        self.save_shortcut2.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.save_shortcut2.activated.connect(self.on_save_and_next)

        for i in range(min(3, self.tab_widget.count())):
            shortcut = QShortcut(QKeySequence(f"Ctrl+{i+1}"), self)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(
                lambda idx=i: self.tab_widget.setCurrentIndex(idx)
            )

    def refresh_data(self, all_characters: Optional[List[str]] = None):
        """
        画面表示時に最新のキャラクター一覧と RaceDatabase をリロードする。
        """
        if all_characters is not None:
            self.all_characters = list(all_characters)

        RaceDatabase.reload_from_file(self.race_data_path)
        self.current_g1_races = {
            char: set(races) for char, races in RaceDatabase.DEFAULT_G1_RACES.items()
        }
        self.remaining_characters = [
            c for c in self.all_characters if c not in self.current_g1_races
        ]

        # 未登録キャラが0人の場合は自動的に全キャラ表示モードに切り替える
        if not self.remaining_characters and self.unregistered_only_cb.isChecked():
            self.unregistered_only_cb.blockSignals(True)
            self.unregistered_only_cb.setChecked(False)
            self.unregistered_only_cb.blockSignals(False)

        self._rebuild_character_combo()
        self._update_progress_display()

    def _rebuild_character_combo(self):
        """未登録のみ / 全キャラ表示の設定に応じてコンボボックスを再構築"""
        current_text = self.chara_combo.currentText()
        self.remaining_characters = [
            c for c in self.all_characters if c not in self.current_g1_races
        ]

        if self.unregistered_only_cb.isChecked():
            target_list = list(self.remaining_characters)
        else:
            target_list = list(self.all_characters)

        self.chara_combo.blockSignals(True)
        self.chara_combo.clear()
        self.chara_combo.addItems(target_list)

        completer = QCompleter(target_list, self.chara_combo)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self.chara_combo.setCompleter(completer)

        if current_text in target_list:
            self.chara_combo.setCurrentText(current_text)
        elif target_list:
            self.chara_combo.setCurrentIndex(0)
        self.chara_combo.blockSignals(False)

        self._load_character_races_to_ui()
        self._update_progress_display()

    def _update_progress_display(self):
        """進捗状況の表示を更新"""
        total = len(self.all_characters)
        registered = sum(1 for c in self.all_characters if c in self.current_g1_races)
        remaining = len(self.remaining_characters)
        self.progress_badge.setText(
            f"未登録: {remaining} 人 / 登録済: {registered} / 全 {total} 人"
        )

    def get_currently_selected_races_set(self) -> Set[str]:
        """全タブから選択されたレース名を抽出して集合(set)として返す"""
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

    def _load_character_races_to_ui(self):
        """現在選択中のキャラクターの登録済みG1レースをチェックボックスに反映"""
        current_char = self.chara_combo.currentText().strip()
        existing_races = self.current_g1_races.get(current_char, set())
        for tab in self.tab_widgets.values():
            tab.set_selected_races(existing_races)
        self.update_summary()

    def _on_character_changed(self, _index: int):
        """キャラクターが切り替えられたとき"""
        self._load_character_races_to_ui()
        self.tab_widget.setCurrentIndex(0)

    def on_skip_clicked(self):
        """保存せずに次のキャラクターへ進む"""
        if self.chara_combo.count() == 0:
            return
        current_idx = self.chara_combo.currentIndex()
        if current_idx < self.chara_combo.count() - 1:
            self.chara_combo.setCurrentIndex(current_idx + 1)
        else:
            self.chara_combo.setCurrentIndex(0)

    def on_save_and_next(self):
        """現在の選択内容を確定し、core/race_data.py に保存して次のウマ娘へ進む"""
        current_char = self.chara_combo.currentText().strip()
        if not current_char:
            QMessageBox.warning(self, "警告", "ウマ娘が選択されていません。")
            return

        selected_races = self.get_currently_selected_races_set()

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

        self.current_g1_races[current_char] = selected_races

        try:
            save_race_data_to_file(self.current_g1_races, self.race_data_path)
        except Exception as e:  # pylint: disable=broad-exception-caught
            QMessageBox.critical(self, "保存エラー", f"race_data.py の保存に失敗しました:\n{e}")
            return

        self.toastRequested.emit(
            f"「{current_char}」のG1レース({len(selected_races)}件)を保存しました", 2500
        )

        if current_char in self.remaining_characters:
            self.remaining_characters.remove(current_char)

        if self.unregistered_only_cb.isChecked():
            combo_idx = self.chara_combo.findText(current_char)
            if combo_idx != -1:
                self.chara_combo.blockSignals(True)
                self.chara_combo.removeItem(combo_idx)
                self.chara_combo.blockSignals(False)

            if not self.remaining_characters:
                self._update_progress_display()
                self.clear_all_tabs()
                QMessageBox.information(
                    self,
                    "登録完了",
                    "すべての未登録キャラクターの確定G1レース登録が完了しました！\n"
                    "全キャラクター表示モードへ切り替えます。"
                )
                self.unregistered_only_cb.setChecked(False)
                return

            self._update_progress_display()
            self._load_character_races_to_ui()
            self.tab_widget.setCurrentIndex(0)
        else:
            self._update_progress_display()
            self.on_skip_clicked()
