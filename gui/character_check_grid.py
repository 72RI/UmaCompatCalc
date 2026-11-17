"""Reusable character checkbox grid widget modeled after G1 Race Editor cards."""

from typing import Dict, List, Set
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QScrollArea, QFrame, QLabel, QCheckBox, QPushButton, QLineEdit
)

from core.i18n import tr, tr_chara, tr_kana_row


KANA_ROWS = [
    ("ア行", "アイウエオァィゥェォヴあいうえおぁぃぅぇぉ"),
    ("カ行", "カキクケコガギグゲゴかきくけこがぎぐげご"),
    ("サ行", "サシスセソザジズゼゾさしすせそざじずぜぞ"),
    ("タ行", "タチツテトダヂヅデドッたちつてとだぢづでどっ"),
    ("ナ行", "ナニヌネノなにぬねの"),
    ("ハ行", "ハヒフヘホバビブベボパピプペポはひふへほばびぶべぼぱぴぷぺぽ"),
    ("マ行", "マミムメモまみむめも"),
    ("ヤ行", "ヤユヨャュョやゆよゃゅょ"),
    ("ラ行", "ラリルレロらりるれろ"),
    ("ワ行・他", "ワヰヱヲンわゐゑをん"),
]


def get_kana_row(name: str) -> str:
    """キャラクター名の先頭文字から五十音の行名を返す。"""
    if not name:
        return "ワ行・他"
    first_char = name[0]
    for row_name, chars in KANA_ROWS:
        if first_char in chars:
            return row_name
    return "ワ行・他"


class CharaGroupCard(QFrame):
    """五十音の行ごとのキャラクター選択カード"""
    selectionChanged = Signal()

    def __init__(self, group_name: str, characters: List[str], parent=None):
        super().__init__(parent)
        self.group_name = group_name
        self.characters = sorted(characters)
        self.checkboxes: Dict[str, QCheckBox] = {}
        self._init_ui()

    def _init_ui(self):
        self.setObjectName("CharaGroupCard")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(6)

        header_layout = QHBoxLayout()
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(6)

        self.title_label = QLabel(f"{tr_kana_row(self.group_name)} ({len(self.characters)})")
        self.title_label.setObjectName("CharaGroupTitle")
        header_layout.addWidget(self.title_label)
        header_layout.addStretch()

        self.sel_all_btn = QPushButton(tr("grid.row_select"))
        self.sel_all_btn.setFixedHeight(22)
        self.sel_all_btn.setStyleSheet("font-size: 11px; padding: 1px 6px;")
        self.sel_all_btn.clicked.connect(lambda: self.set_group_checked(True))
        header_layout.addWidget(self.sel_all_btn)

        self.clear_btn = QPushButton(tr("grid.row_clear"))
        self.clear_btn.setFixedHeight(22)
        self.clear_btn.setStyleSheet("font-size: 11px; padding: 1px 6px;")
        self.clear_btn.clicked.connect(lambda: self.set_group_checked(False))
        header_layout.addWidget(self.clear_btn)

        layout.addLayout(header_layout)

        grid = QGridLayout()
        grid.setContentsMargins(0, 2, 0, 0)
        grid.setSpacing(4)

        for idx, chara in enumerate(self.characters):
            cb = QCheckBox(tr_chara(chara))
            cb.setStyleSheet(
                "QCheckBox { background: transparent; border: none; "
                "padding: 2px 0px; font-size: 12px; }"
            )
            cb.toggled.connect(self._on_checkbox_toggled)
            self.checkboxes[chara] = cb
            row = idx // 2
            col = idx % 2
            grid.addWidget(cb, row, col)

        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        layout.addLayout(grid)
        layout.addStretch(1)

    def _on_checkbox_toggled(self, _checked: bool):
        self.selectionChanged.emit()

    def set_group_checked(self, checked: bool):
        """このカード内の表示中チェックボックスを一括でON/OFFする。"""
        changed = False
        for cb in self.checkboxes.values():
            if not cb.isHidden() and cb.isChecked() != checked:
                cb.blockSignals(True)
                cb.setChecked(checked)
                cb.blockSignals(False)
                changed = True
        if changed:
            self.selectionChanged.emit()

    def apply_filter(self, keyword: str) -> int:
        """検索キーワードに一致するキャラクターのみ表示し、表示件数を返す。"""
        visible_count = 0
        kw = keyword.strip().lower()
        for chara, cb in self.checkboxes.items():
            matched = (not kw) or (kw in chara.lower()) or (kw in cb.text().lower())
            cb.setVisible(matched)
            if matched:
                visible_count += 1
        self.setVisible(visible_count > 0)
        return visible_count

    def retranslate_ui(self):
        """現在の言語に合わせてカード内テキストを更新する。"""
        self.title_label.setText(f"{tr_kana_row(self.group_name)} ({len(self.characters)})")
        self.sel_all_btn.setText(tr("grid.row_select"))
        self.clear_btn.setText(tr("grid.row_clear"))
        for chara, cb in self.checkboxes.items():
            cb.setText(tr_chara(chara))


class CharacterCheckGridWidget(QWidget):
    """
    G1レース編集画面のカード＆チェックボックス構造を流用した
    キャラクター複数選択用グリッドウィジェット。
    """
    selectionChanged = Signal()

    def __init__(self, characters: List[str] = None, show_footer: bool = True, parent=None):
        super().__init__(parent)
        self.all_characters: List[str] = list(characters) if characters else []
        self.show_footer = show_footer
        self.cards: List[CharaGroupCard] = []
        self.checkbox_map: Dict[str, QCheckBox] = {}
        self._init_ui()
        if self.all_characters:
            self.set_characters(self.all_characters)

    def _init_ui(self):
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(8)

        # 1. フィルタ＆一括操作ツールバー
        toolbar_layout = QHBoxLayout()
        toolbar_layout.setContentsMargins(0, 0, 0, 0)
        toolbar_layout.setSpacing(8)

        self.filter_label = QLabel(tr("grid.search_label"))
        self.filter_label.setStyleSheet("font-weight: bold; font-size: 12px;")
        toolbar_layout.addWidget(self.filter_label)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText(tr("grid.search_placeholder"))
        self.search_input.setClearButtonEnabled(True)
        self.search_input.setMaximumWidth(260)
        self.search_input.textChanged.connect(self._on_filter_changed)
        toolbar_layout.addWidget(self.search_input)

        toolbar_layout.addStretch()

        self.select_all_btn = QPushButton(tr("grid.select_all"))
        self.select_all_btn.clicked.connect(self.select_all)
        toolbar_layout.addWidget(self.select_all_btn)

        self.clear_all_btn = QPushButton(tr("grid.clear_all"))
        self.clear_all_btn.clicked.connect(self.clear_all)
        toolbar_layout.addWidget(self.clear_all_btn)

        self.invert_btn = QPushButton(tr("grid.invert"))
        self.invert_btn.clicked.connect(self.invert_selection)
        toolbar_layout.addWidget(self.invert_btn)

        root_layout.addLayout(toolbar_layout)

        # 2. スクロールエリア＆五十音カードグリッド
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setObjectName("CharaCheckScrollArea")

        self.grid_container = QWidget()
        self.grid_container.setObjectName("CharaCheckContainer")
        self.grid_layout = QGridLayout(self.grid_container)
        self.grid_layout.setContentsMargins(8, 8, 8, 8)
        self.grid_layout.setSpacing(10)
        self.grid_layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        self.scroll_area.setWidget(self.grid_container)
        root_layout.addWidget(self.scroll_area, stretch=1)

        # 3. フッターサマリー
        self.footer_card = QFrame()
        self.footer_card.setObjectName("FooterCard")
        footer_layout = QVBoxLayout(self.footer_card)
        footer_layout.setContentsMargins(12, 8, 12, 8)
        footer_layout.setSpacing(4)

        summary_header = QHBoxLayout()
        self.summary_title = QLabel(tr("grid.selected_title"))
        self.summary_title.setStyleSheet("font-weight: bold; font-size: 12px;")
        summary_header.addWidget(self.summary_title)

        self.count_badge = QLabel(tr("grid.count_badge", count=0, total=0))
        self.count_badge.setStyleSheet("font-weight: bold; color: #0097a7; font-size: 12px;")
        summary_header.addWidget(self.count_badge)
        summary_header.addStretch()

        footer_layout.addLayout(summary_header)

        self.summary_label = QLabel(tr("grid.none_selected"))
        self.summary_label.setWordWrap(True)
        self.summary_label.setStyleSheet("font-size: 12px; color: #888888; font-style: italic;")
        footer_layout.addWidget(self.summary_label)

        if not self.show_footer:
            self.footer_card.hide()
        root_layout.addWidget(self.footer_card)

    def set_characters(self, characters: List[str]):
        """キャラクター一覧をセットし、五十音順カードを再構築する。"""
        currently_selected = self.get_selected_characters()
        self.all_characters = list(characters)
        self.cards.clear()
        self.checkbox_map.clear()

        while self.grid_layout.count():
            item = self.grid_layout.takeAt(0)
            w = item.widget() if item else None
            if w:
                w.deleteLater()

        for r in range(self.grid_layout.rowCount() + 2):
            self.grid_layout.setRowStretch(r, 0)

        grouped: Dict[str, List[str]] = {row_name: [] for row_name, _ in KANA_ROWS}
        for c in self.all_characters:
            row_name = get_kana_row(c)
            grouped.setdefault(row_name, []).append(c)

        active_groups = [
            (row_name, grouped[row_name])
            for row_name, _ in KANA_ROWS
            if grouped.get(row_name)
        ]

        for idx, (row_name, char_list) in enumerate(active_groups):
            card = CharaGroupCard(row_name, char_list, self.grid_container)
            card.selectionChanged.connect(self._on_internal_selection_changed)
            self.cards.append(card)
            self.checkbox_map.update(card.checkboxes)

            row = idx // 2
            col = idx % 2
            self.grid_layout.addWidget(card, row, col)

        self.grid_layout.setColumnStretch(0, 1)
        self.grid_layout.setColumnStretch(1, 1)
        self.grid_layout.setRowStretch((len(active_groups) + 1) // 2, 1)

        if currently_selected:
            self.set_selected_characters(currently_selected)
        else:
            self.update_summary()

        if self.search_input.text():
            self._on_filter_changed(self.search_input.text())

    def _on_internal_selection_changed(self):
        self.update_summary()
        self.selectionChanged.emit()

    def _on_filter_changed(self, text: str):
        for card in self.cards:
            card.apply_filter(text)

    def get_selected_characters(self) -> Set[str]:
        """現在チェックされているキャラクター名の集合を返す。"""
        return {
            name for name, cb in self.checkbox_map.items() if cb.isChecked()
        }

    def set_selected_characters(self, selected: Set[str]):
        """指定されたキャラクター集合にチェック状態を合わせる。"""
        target_set = set(selected)
        for name, cb in self.checkbox_map.items():
            cb.blockSignals(True)
            cb.setChecked(name in target_set)
            cb.blockSignals(False)
        self.update_summary()
        self.selectionChanged.emit()

    def select_all(self):
        """表示中の全キャラクターを選択する。"""
        for cb in self.checkbox_map.values():
            if not cb.isHidden():
                cb.blockSignals(True)
                cb.setChecked(True)
                cb.blockSignals(False)
        self.update_summary()
        self.selectionChanged.emit()

    def clear_all(self):
        """表示中の全キャラクターの選択を解除する。"""
        for cb in self.checkbox_map.values():
            if not cb.isHidden():
                cb.blockSignals(True)
                cb.setChecked(False)
                cb.blockSignals(False)
        self.update_summary()
        self.selectionChanged.emit()

    def invert_selection(self):
        """表示中のキャラクターの選択状態を反転する。"""
        for cb in self.checkbox_map.values():
            if not cb.isHidden():
                cb.blockSignals(True)
                cb.setChecked(not cb.isChecked())
                cb.blockSignals(False)
        self.update_summary()
        self.selectionChanged.emit()

    def update_summary(self):
        """フッターの選択人数と一覧表示を更新する。"""
        selected = sorted(list(self.get_selected_characters()))
        total = len(self.all_characters)
        count = len(selected)
        self.count_badge.setText(tr("grid.count_badge", count=count, total=total))

        if not selected:
            self.summary_label.setText(tr("grid.none_selected"))
            self.summary_label.setStyleSheet(
                "font-size: 12px; color: #888888; font-style: italic;"
            )
        else:
            display_names = [tr_chara(c) for c in selected[:35]]
            if len(selected) <= 35:
                display_text = " / ".join(display_names)
            else:
                display_text = " / ".join(display_names) + tr(
                    "grid.more_suffix", count=len(selected) - 35
                )
            self.summary_label.setText(display_text)
            self.summary_label.setStyleSheet("font-size: 12px; font-weight: bold;")

    def retranslate_ui(self):
        """現在の言語に合わせてツールバー・カード・フッターを再翻訳する。"""
        self.filter_label.setText(tr("grid.search_label"))
        self.search_input.setPlaceholderText(tr("grid.search_placeholder"))
        self.select_all_btn.setText(tr("grid.select_all"))
        self.clear_all_btn.setText(tr("grid.clear_all"))
        self.invert_btn.setText(tr("grid.invert"))
        self.summary_title.setText(tr("grid.selected_title"))
        for card in self.cards:
            card.retranslate_ui()
        self.update_summary()
