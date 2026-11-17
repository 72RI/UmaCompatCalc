"""Profile Editor Page and Slot Character Selector Dialog for UmaSearch."""

from typing import List, Optional, Set, Tuple

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QWidget, QDialog, QVBoxLayout, QHBoxLayout,
    QFrame, QLabel, QPushButton, QComboBox,
    QCheckBox, QTabWidget, QInputDialog, QMessageBox
)

from core.i18n import tr, tr_chara
from core.profile_data import ProfileManager
from gui.character_check_grid import CharacterCheckGridWidget


class ProfileEditorPage(QWidget):
    """
    QStackedWidget 内に配置されるキャラクタープロファイル管理・編集ページ。
    保存時は settings.json のみを更新し、探索画面へのフレーム切替時に一括リロードされる。
    """
    backRequested = Signal()
    toastRequested = Signal(str, int)

    def __init__(
        self,
        profile_manager: ProfileManager,
        all_characters: Optional[List[str]] = None,
        parent=None
    ):
        super().__init__(parent)
        self.profile_manager = profile_manager
        self.all_characters: List[str] = list(all_characters) if all_characters else []
        self._init_ui()
        if self.all_characters:
            self.refresh_data(self.all_characters)

    def _init_ui(self):
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(4, 4, 4, 4)
        root_layout.setSpacing(10)

        # 1. 最上部ヘッダーカード
        header_card = QFrame()
        header_card.setObjectName("HeaderCard")
        header_layout = QHBoxLayout(header_card)
        header_layout.setContentsMargins(12, 10, 12, 10)
        header_layout.setSpacing(8)

        self.back_btn = QPushButton(tr("common.back_to_search"))
        self.back_btn.setToolTip(tr("common.back_to_search_tip"))
        self.back_btn.clicked.connect(self.backRequested.emit)
        header_layout.addWidget(self.back_btn)

        self.prof_label = QLabel(tr("profile.label"))
        self.prof_label.setStyleSheet("font-weight: bold; font-size: 13px;")
        header_layout.addWidget(self.prof_label)

        self.profile_combo = QComboBox()
        self.profile_combo.setMinimumWidth(190)
        self.profile_combo.currentIndexChanged.connect(self._on_profile_changed)
        header_layout.addWidget(self.profile_combo)

        self.new_btn = QPushButton(tr("profile.new"))
        self.new_btn.setToolTip(tr("profile.new_tip"))
        self.new_btn.clicked.connect(self._on_new_profile)
        header_layout.addWidget(self.new_btn)

        self.rename_btn = QPushButton(tr("profile.rename"))
        self.rename_btn.setToolTip(tr("profile.rename_tip"))
        self.rename_btn.clicked.connect(self._on_rename_profile)
        header_layout.addWidget(self.rename_btn)

        self.delete_btn = QPushButton(tr("profile.delete"))
        self.delete_btn.setToolTip(tr("profile.delete_tip"))
        self.delete_btn.clicked.connect(self._on_delete_profile)
        header_layout.addWidget(self.delete_btn)

        self.active_exclude_cb = QCheckBox(tr("profile.apply_global_exclude"))
        self.active_exclude_cb.setToolTip(tr("profile.apply_global_exclude_tip"))
        self.active_exclude_cb.toggled.connect(self._on_active_exclude_toggled)
        header_layout.addWidget(self.active_exclude_cb)

        header_layout.addStretch()

        self.save_btn = QPushButton(tr("profile.save"))
        self.save_btn.setObjectName("SaveBtn")
        self.save_btn.setStyleSheet(
            "QPushButton#SaveBtn { font-weight: bold; padding: 6px 14px; "
            "background-color: #00838f; color: #ffffff; border-radius: 4px; }\n"
            "QPushButton#SaveBtn:hover { background-color: #0097a7; }"
        )
        self.save_btn.setToolTip(tr("profile.save_tip"))
        self.save_btn.clicked.connect(self.on_save_profile)
        header_layout.addWidget(self.save_btn)

        root_layout.addWidget(header_card)

        # 2. 中央〜下部：キャラクターチェックボックスグリッド
        self.check_grid = CharacterCheckGridWidget(
            characters=self.all_characters, show_footer=True, parent=self
        )
        root_layout.addWidget(self.check_grid, stretch=1)

        # ショートカット設定
        self.save_shortcut1 = QShortcut(QKeySequence("Ctrl+S"), self)
        self.save_shortcut1.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.save_shortcut1.activated.connect(self.on_save_profile)

        self.save_shortcut2 = QShortcut(QKeySequence("Ctrl+Return"), self)
        self.save_shortcut2.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.save_shortcut2.activated.connect(self.on_save_profile)

        self.save_shortcut3 = QShortcut(QKeySequence("Ctrl+Enter"), self)
        self.save_shortcut3.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.save_shortcut3.activated.connect(self.on_save_profile)

    def refresh_data(self, all_characters: Optional[List[str]] = None):
        """画面切替時に最新のキャラクターリストとプロファイル設定をリロードする"""
        if all_characters is not None:
            if all_characters != self.all_characters:
                self.all_characters = list(all_characters)
                self.check_grid.set_characters(self.all_characters)

        self.profile_manager.reload()
        self._rebuild_profile_combo()

    def _rebuild_profile_combo(self, select_name: Optional[str] = None):
        current = select_name or self.profile_combo.currentText()
        names = self.profile_manager.get_profile_names()

        self.profile_combo.blockSignals(True)
        self.profile_combo.clear()
        self.profile_combo.addItems(names)
        if current in names:
            self.profile_combo.setCurrentText(current)
        elif names:
            self.profile_combo.setCurrentIndex(0)
        self.profile_combo.blockSignals(False)

        self._load_current_profile_to_ui()

    def _load_current_profile_to_ui(self):
        prof_name = self.profile_combo.currentText().strip()
        if not prof_name:
            self.check_grid.clear_all()
            return

        chars = self.profile_manager.get_profile(prof_name)
        self.check_grid.set_selected_characters(chars)

        is_active_excl = (self.profile_manager.active_exclude_profile == prof_name)
        self.active_exclude_cb.blockSignals(True)
        self.active_exclude_cb.setChecked(is_active_excl)
        self.active_exclude_cb.blockSignals(False)

    def _on_profile_changed(self, _index: int):
        self._load_current_profile_to_ui()

    def _on_active_exclude_toggled(self, checked: bool):
        prof_name = self.profile_combo.currentText().strip()
        if not prof_name:
            return
        if checked:
            self.profile_manager.set_active_exclude_profile(prof_name)
            self.toastRequested.emit(
                tr("profile.toast_global_set", name=prof_name), 2500
            )
        else:
            if self.profile_manager.active_exclude_profile == prof_name:
                self.profile_manager.set_active_exclude_profile(None)
                self.toastRequested.emit(tr("profile.toast_global_unset"), 2500)

    def _on_new_profile(self):
        name, ok = QInputDialog.getText(
            self, tr("profile.new_title"), tr("profile.new_prompt")
        )
        if not ok or not name.strip():
            return
        clean_name = name.strip()
        if clean_name in self.profile_manager.get_profile_names():
            QMessageBox.warning(
                self, tr("profile.dup_title"), tr("profile.dup_body", name=clean_name)
            )
            return

        self.profile_manager.save_profile(clean_name, set())
        self._rebuild_profile_combo(select_name=clean_name)
        self.toastRequested.emit(tr("profile.created_toast", name=clean_name), 2500)

    def _on_rename_profile(self):
        old_name = self.profile_combo.currentText().strip()
        if not old_name:
            return
        new_name, ok = QInputDialog.getText(
            self, tr("profile.rename_title"), tr("profile.rename_prompt"), text=old_name
        )
        if not ok or not new_name.strip():
            return
        clean_new = new_name.strip()
        if clean_new == old_name:
            return
        if clean_new in self.profile_manager.get_profile_names():
            QMessageBox.warning(
                self, tr("profile.dup_title"), tr("profile.dup_body", name=clean_new)
            )
            return

        if self.profile_manager.rename_profile(old_name, clean_new):
            self._rebuild_profile_combo(select_name=clean_new)
            self.toastRequested.emit(
                tr("profile.renamed_toast", old_name=old_name, new_name=clean_new), 2500
            )

    def _on_delete_profile(self):
        prof_name = self.profile_combo.currentText().strip()
        if not prof_name:
            return
        reply = QMessageBox.question(
            self,
            tr("profile.delete_title"),
            tr("profile.delete_body", name=prof_name),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        if self.profile_manager.delete_profile(prof_name):
            self._rebuild_profile_combo()
            self.toastRequested.emit(tr("profile.deleted_toast", name=prof_name), 2500)

    def on_save_profile(self):
        """現在のチェックボックス選択状態をプロファイルに保存する"""
        prof_name = self.profile_combo.currentText().strip()
        if not prof_name:
            QMessageBox.warning(self, tr("common.warning"), tr("profile.warn_no_target"))
            return

        selected_chars = self.check_grid.get_selected_characters()
        self.profile_manager.save_profile(prof_name, selected_chars)
        self.toastRequested.emit(
            tr("profile.saved_toast", name=prof_name, count=len(selected_chars)), 2500
        )

    def retranslate_ui(self):
        """現在の言語に合わせて画面内テキストを再翻訳する"""
        self.back_btn.setText(tr("common.back_to_search"))
        self.back_btn.setToolTip(tr("common.back_to_search_tip"))
        self.prof_label.setText(tr("profile.label"))
        self.new_btn.setText(tr("profile.new"))
        self.new_btn.setToolTip(tr("profile.new_tip"))
        self.rename_btn.setText(tr("profile.rename"))
        self.rename_btn.setToolTip(tr("profile.rename_tip"))
        self.delete_btn.setText(tr("profile.delete"))
        self.delete_btn.setToolTip(tr("profile.delete_tip"))
        self.active_exclude_cb.setText(tr("profile.apply_global_exclude"))
        self.active_exclude_cb.setToolTip(tr("profile.apply_global_exclude_tip"))
        self.save_btn.setText(tr("profile.save"))
        self.save_btn.setToolTip(tr("profile.save_tip"))
        self.check_grid.retranslate_ui()


class SlotSelectorDialog(QDialog):
    """
    親・祖父母スロット横のボタンから呼び出される候補キャラクター選択ダイアログ。
    従来の QFileDialog による .txt 読み込みを完全に置き換える。
    - タブ1: 定義済みプロファイルからロード（反転オプション付き）
    - タブ2: 一回限りのキャラクターリストをチェックボックスで直接選択（プロファイル保存も可能）
    """
    openProfileEditorRequested = Signal()

    def __init__(
        self,
        slot_label: str,
        profile_manager: ProfileManager,
        available_characters: List[str],
        all_characters: List[str],
        initial_selected: Optional[List[str]] = None,
        parent=None
    ):
        super().__init__(parent)
        self.setWindowTitle(tr("slot.dialog_title", slot=slot_label))
        self.resize(780, 600)
        self.setMinimumSize(660, 480)

        self.profile_manager = profile_manager
        self.available_characters = list(available_characters)
        self.available_set = set(available_characters)
        self.all_characters = list(all_characters)
        self.initial_selected = set(initial_selected) if initial_selected else set()

        # 戻り値: (表示ラベル, 選択された有効キャラクターリスト) / クリア時は ("CLEAR", [])
        self.result_selection: Optional[Tuple[str, List[str]]] = None

        self._init_ui()

    def _init_ui(self):
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(14, 14, 14, 14)
        root_layout.setSpacing(10)

        self.tab_widget = QTabWidget()

        # ======================================================================
        # タブ1: プロファイルからロード
        # ======================================================================
        tab1 = QWidget()
        tab1_layout = QVBoxLayout(tab1)
        tab1_layout.setContentsMargins(14, 14, 14, 14)
        tab1_layout.setSpacing(12)

        prof_row = QHBoxLayout()
        prof_label = QLabel(tr("slot.use_profile"))
        prof_label.setStyleSheet("font-weight: bold; font-size: 13px;")
        prof_row.addWidget(prof_label)

        self.profile_combo = QComboBox()
        self.profile_combo.setMinimumWidth(240)
        self.profile_combo.addItems(self.profile_manager.get_profile_names())
        self.profile_combo.currentIndexChanged.connect(self._update_profile_preview)
        prof_row.addWidget(self.profile_combo)

        self.invert_profile_cb = QCheckBox(tr("slot.invert_profile"))
        self.invert_profile_cb.setToolTip(tr("slot.invert_profile_tip"))
        self.invert_profile_cb.toggled.connect(self._update_profile_preview)
        prof_row.addWidget(self.invert_profile_cb)

        prof_row.addStretch()

        edit_prof_btn = QPushButton(tr("slot.open_editor"))
        edit_prof_btn.clicked.connect(self._on_open_profile_editor)
        prof_row.addWidget(edit_prof_btn)

        tab1_layout.addLayout(prof_row)

        preview_card = QFrame()
        preview_card.setObjectName("FooterCard")
        preview_layout = QVBoxLayout(preview_card)
        preview_layout.setContentsMargins(12, 10, 12, 10)
        preview_layout.setSpacing(6)

        self.preview_count_label = QLabel(tr("slot.preview_count", count=0))
        self.preview_count_label.setStyleSheet(
            "font-weight: bold; color: #0097a7; font-size: 13px;"
        )
        preview_layout.addWidget(self.preview_count_label)

        self.preview_chars_label = QLabel("")
        self.preview_chars_label.setWordWrap(True)
        self.preview_chars_label.setStyleSheet("font-size: 12px;")
        preview_layout.addWidget(self.preview_chars_label)

        tab1_layout.addWidget(preview_card, stretch=1)
        self.tab_widget.addTab(tab1, tr("slot.tab_profile"))

        # ======================================================================
        # タブ2: 一回限りのキャラクターリスト選択（チェックボックス）
        # ======================================================================
        tab2 = QWidget()
        tab2_layout = QVBoxLayout(tab2)
        tab2_layout.setContentsMargins(10, 10, 10, 10)
        tab2_layout.setSpacing(8)

        tab2_top_row = QHBoxLayout()
        tab2_info = QLabel(tr("slot.custom_info"))
        tab2_info.setStyleSheet("font-size: 12px;")
        tab2_top_row.addWidget(tab2_info)
        tab2_top_row.addStretch()

        save_as_prof_btn = QPushButton(tr("slot.save_as_profile"))
        save_as_prof_btn.clicked.connect(self._on_save_custom_as_profile)
        tab2_top_row.addWidget(save_as_prof_btn)
        tab2_layout.addLayout(tab2_top_row)

        self.custom_check_grid = CharacterCheckGridWidget(
            characters=self.available_characters, show_footer=True, parent=tab2
        )
        if self.initial_selected:
            self.custom_check_grid.set_selected_characters(self.initial_selected)
        tab2_layout.addWidget(self.custom_check_grid, stretch=1)

        self.tab_widget.addTab(tab2, tr("slot.tab_custom"))

        # 既にカスタム選択等がある場合はタブ2を初期表示にする
        if self.initial_selected:
            self.tab_widget.setCurrentIndex(1)

        root_layout.addWidget(self.tab_widget, stretch=1)

        # ======================================================================
        # 下部アクションボタン
        # ======================================================================
        bottom_layout = QHBoxLayout()
        clear_slot_btn = QPushButton(tr("slot.clear_slot"))
        clear_slot_btn.clicked.connect(self._on_clear_slot)
        bottom_layout.addWidget(clear_slot_btn)

        bottom_layout.addStretch()

        cancel_btn = QPushButton(tr("common.cancel"))
        cancel_btn.clicked.connect(self.reject)
        bottom_layout.addWidget(cancel_btn)

        apply_btn = QPushButton(tr("slot.apply_slot"))
        apply_btn.setObjectName("SaveBtn")
        apply_btn.setStyleSheet(
            "QPushButton#SaveBtn { font-weight: bold; padding: 6px 18px; "
            "background-color: #00838f; color: #ffffff; border-radius: 4px; }\n"
            "QPushButton#SaveBtn:hover { background-color: #0097a7; }"
        )
        apply_btn.clicked.connect(self._on_apply)
        bottom_layout.addWidget(apply_btn)

        root_layout.addLayout(bottom_layout)

        self._update_profile_preview()

    def _get_profile_effective_chars(self) -> List[str]:
        prof_name = self.profile_combo.currentText().strip()
        if not prof_name:
            return []
        raw_set = self.profile_manager.get_profile(prof_name)
        if self.invert_profile_cb.isChecked():
            target = [c for c in self.available_characters if c not in raw_set]
        else:
            target = [c for c in self.available_characters if c in raw_set]
        return target

    def _update_profile_preview(self):
        effective = self._get_profile_effective_chars()
        self.preview_count_label.setText(
            tr("slot.preview_count", count=len(effective))
        )
        if not effective:
            self.preview_chars_label.setText(tr("slot.preview_empty"))
            self.preview_chars_label.setStyleSheet(
                "font-size: 12px; color: #888888; font-style: italic;"
            )
        else:
            self.preview_chars_label.setText(" / ".join(tr_chara(c) for c in effective))
            self.preview_chars_label.setStyleSheet("font-size: 12px; font-weight: bold;")

    def _on_save_custom_as_profile(self):
        selected = self.custom_check_grid.get_selected_characters()
        if not selected:
            QMessageBox.warning(self, tr("common.warning"), tr("slot.warn_empty_save"))
            return
        name, ok = QInputDialog.getText(
            self, tr("slot.save_new_title"), tr("slot.save_new_prompt")
        )
        if not ok or not name.strip():
            return
        clean_name = name.strip()
        self.profile_manager.save_profile(clean_name, selected)

        self.profile_combo.blockSignals(True)
        self.profile_combo.clear()
        self.profile_combo.addItems(self.profile_manager.get_profile_names())
        self.profile_combo.setCurrentText(clean_name)
        self.profile_combo.blockSignals(False)
        self._update_profile_preview()
        QMessageBox.information(
            self,
            tr("slot.save_new_done_title"),
            tr("slot.save_new_done_body", name=clean_name, count=len(selected)),
        )

    def _on_open_profile_editor(self):
        self.openProfileEditorRequested.emit()
        self.reject()

    def _on_clear_slot(self):
        self.result_selection = ("CLEAR", [])
        self.accept()

    def _on_apply(self):
        if self.tab_widget.currentIndex() == 0:
            prof_name = self.profile_combo.currentText().strip()
            if not prof_name:
                QMessageBox.warning(self, tr("common.warning"), tr("slot.warn_no_profile"))
                return
            effective = self._get_profile_effective_chars()
            if not effective:
                QMessageBox.warning(
                    self, tr("common.warning"), tr("slot.warn_zero_candidates")
                )
                return
            suffix = tr("search.slot_label_inverted") if self.invert_profile_cb.isChecked() else ""
            label = tr("search.slot_label_profile", name=prof_name, suffix=suffix, count=len(effective))
            self.result_selection = (label, effective)
            self.accept()
        else:
            selected = [
                c for c in self.available_characters
                if c in self.custom_check_grid.get_selected_characters()
            ]
            if not selected:
                QMessageBox.warning(
                    self, tr("common.warning"), tr("slot.warn_zero_checked")
                )
                return
            label = tr("search.slot_label_custom", count=len(selected))
            self.result_selection = (label, selected)
            self.accept()
