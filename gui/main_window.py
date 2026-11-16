"""Main application window for UmaSearch."""

import sys
from os.path import basename
from typing import List, Dict, Optional
from traceback import print_exception

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QGridLayout, QScrollArea,
    QPushButton, QSizePolicy, QLabel, QHBoxLayout, QVBoxLayout, QComboBox,
    QStyle, QSpinBox, QCheckBox, QAbstractSpinBox, QStackedWidget
)

from core.constants import FILE_PATH
from core.puzzle import PuzzleStructure
from core.storage import (
    get_data_dir, _get_cache_file, load_settings, save_settings, update_file,
    UpdateResult
)
from core.searcher import CompatibilitySearcher
from core.profile_data import ProfileManager
from gui.theme import get_global_stylesheet
from gui.layout import AnimatedFlowLayout
from gui.widgets import ClickableBox, LightboxOverlay
from gui.toast import ToastManager
from gui.stream import EmittingStream
from gui.worker import SearchWorker
from gui.g1_editor_page import G1RaceEditorPage
from gui.profile_editor_page import ProfileEditorPage, SlotSelectorDialog


class MainWindow(QMainWindow):
    """MainWindow Class"""

    PAGE_SEARCH = 0
    PAGE_G1_EDITOR = 1
    PAGE_PROFILE_EDITOR = 2

    def __init__(self):
        """__init__ function"""
        super().__init__()
        self.setMinimumSize(820, 620)
        self.setWindowTitle("UmaSearch GUI版")
        self.apply_theme()
        QApplication.styleHints().colorSchemeChanged.connect(self.apply_theme)
        self._search_start_toast = None
        self._processing_toast = None
        self._startup_toast_shown = False
        self._search_thread = None
        self._is_processing = False
        self.searcher: Optional[CompatibilitySearcher] = None
        self.profile_manager = ProfileManager()
        self._expand_warned = False

        self._init_menu_bar()
        self._init_central_widgets()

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

    def _init_menu_bar(self):
        """メニューバーの構築"""
        menu_bar = self.menuBar()
        options_menu = menu_bar.addMenu("オプション")

        # 1. 画面切替（QStackedWidget 内部フレーム切替）
        self.page_action_group = QActionGroup(self)
        self.page_action_group.setExclusive(True)

        self.show_search_action = QAction("継承探索画面を表示", self)
        self.show_search_action.setCheckable(True)
        self.show_search_action.setChecked(True)
        self.show_search_action.setShortcut(QKeySequence("Ctrl+Shift+1"))
        self.show_search_action.triggered.connect(lambda: self.switch_page(self.PAGE_SEARCH))
        self.page_action_group.addAction(self.show_search_action)
        options_menu.addAction(self.show_search_action)

        self.show_g1_editor_action = QAction("G1レースボーナス編集画面を開く", self)
        self.show_g1_editor_action.setCheckable(True)
        self.show_g1_editor_action.setShortcut(QKeySequence("Ctrl+Shift+2"))
        self.show_g1_editor_action.triggered.connect(lambda: self.switch_page(self.PAGE_G1_EDITOR))
        self.page_action_group.addAction(self.show_g1_editor_action)
        options_menu.addAction(self.show_g1_editor_action)

        self.show_profile_editor_action = QAction("キャラクタープロファイル編集画面を開く", self)
        self.show_profile_editor_action.setCheckable(True)
        self.show_profile_editor_action.setShortcut(QKeySequence("Ctrl+Shift+3"))
        self.show_profile_editor_action.triggered.connect(
            lambda: self.switch_page(self.PAGE_PROFILE_EDITOR)
        )
        self.page_action_group.addAction(self.show_profile_editor_action)
        options_menu.addAction(self.show_profile_editor_action)

        options_menu.addSeparator()

        # 2. プロファイルによるグローバル除外管理
        self.exclude_profile_menu = options_menu.addMenu("除外プロファイルの選択・切替")

        self.reload_excl_action = QAction("現在の除外プロファイルをリロード", self)
        self.reload_excl_action.triggered.connect(self._on_reload_exclude_profile)
        options_menu.addAction(self.reload_excl_action)

        self.unload_excl_action = QAction("除外プロファイルのアンロード", self)
        self.unload_excl_action.setEnabled(False)
        self.unload_excl_action.triggered.connect(self._on_unload_exclude_profile)
        options_menu.addAction(self.unload_excl_action)

        options_menu.addSeparator()

        # 3. 共通レースボーナス設定
        self.race_bonus_action = QAction("共通レースボーナス(+3点/G1)を考慮する", self)
        self.race_bonus_action.setCheckable(True)
        self.race_bonus_action.toggled.connect(self._on_race_bonus_toggled)
        options_menu.addAction(self.race_bonus_action)

    def _init_central_widgets(self):
        """QStackedWidget と各内部フレームページの構築"""
        central_widget = QWidget()
        central_widget.setObjectName("CentralWidget")
        self.setCentralWidget(central_widget)

        central_layout = QVBoxLayout(central_widget)
        central_layout.setContentsMargins(10, 10, 10, 10)
        central_layout.setSpacing(0)

        self.stacked_widget = QStackedWidget(central_widget)
        central_layout.addWidget(self.stacked_widget)

        # Page 0: 継承探索画面
        self.search_page = QWidget()
        self._init_search_page_ui(self.search_page)
        self.stacked_widget.addWidget(self.search_page)

        # Page 1: G1レースボーナス編集画面
        self.g1_editor_page = G1RaceEditorPage(parent=self.stacked_widget)
        self.g1_editor_page.backRequested.connect(lambda: self.switch_page(self.PAGE_SEARCH))
        self.g1_editor_page.toastRequested.connect(
            lambda msg, dur: self.toast_manager.show_toast(msg, duration=dur)
        )
        self.stacked_widget.addWidget(self.g1_editor_page)

        # Page 2: キャラクタープロファイル編集画面
        self.profile_editor_page = ProfileEditorPage(
            profile_manager=self.profile_manager,
            parent=self.stacked_widget
        )
        self.profile_editor_page.backRequested.connect(lambda: self.switch_page(self.PAGE_SEARCH))
        self.profile_editor_page.toastRequested.connect(
            lambda msg, dur: self.toast_manager.show_toast(msg, duration=dur)
        )
        self.stacked_widget.addWidget(self.profile_editor_page)

        self.stacked_widget.currentChanged.connect(self._on_page_changed)

    def _init_search_page_ui(self, page_widget: QWidget):
        """Page 0: 継承探索画面のUI構築"""
        outer_grid = QGridLayout(page_widget)
        outer_grid.setContentsMargins(0, 0, 0, 0)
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
                    ref_btn.setIcon(
                        self.style().standardIcon(QStyle.StandardPixmap.SP_FileDialogListView)
                    )
                    ref_btn.setToolTip(
                        "プロファイルまたはチェックボックスから候補ウマ娘リストを指定します"
                    )
                    ref_btn.setFixedSize(24, 24)
                    ref_btn.clicked.connect(
                        lambda chk=False, c=combo, r=row, cl=col: self.open_slot_selector_dialog(c, r, cl)
                    ) # pylint: disable=no-member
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
        grid_submit.addWidget(expand_container, 0, 0, 1, 1)
        self.submit_btn = QPushButton("探索")
        self.submit_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.submit_btn.setEnabled(False)
        self.submit_btn.clicked.connect(self.on_submit_clicked) # pylint: disable=no-member
        grid_submit.addWidget(self.submit_btn, 1, 0, 1, 1)
        grid_submit.setRowStretch(0, 1)
        grid_submit.setRowStretch(1, 3)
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

    def switch_page(self, page_index: int):
        """QStackedWidget の表示ページを切り替える"""
        if not self.searcher and page_index != self.PAGE_SEARCH:
            self.toast_manager.show_toast("初期化が完了していません", duration=3000)
            self.show_search_action.setChecked(True)
            return
        self.stacked_widget.setCurrentIndex(page_index)

    def _on_page_changed(self, page_index: int):
        """
        QStackedWidget のフレーム切替時に発火。
        - 探索画面へ戻った際は最新レースデータ・プロファイルを1回だけ強制リロードする。
        - 各編集画面へ遷移した際は対象画面のデータを最新化する。
        """
        if page_index == self.PAGE_SEARCH:
            self.show_search_action.setChecked(True)
            self.setWindowTitle("UmaSearch GUI版")
            if self.searcher:
                self._reload_all_into_search_page()
        elif page_index == self.PAGE_G1_EDITOR:
            self.show_g1_editor_action.setChecked(True)
            self.setWindowTitle("UmaSearch GUI版 - G1レースボーナス編集")
            chars = self.searcher.characters if self.searcher else []
            self.g1_editor_page.refresh_data(chars)
        elif page_index == self.PAGE_PROFILE_EDITOR:
            self.show_profile_editor_action.setChecked(True)
            self.setWindowTitle("UmaSearch GUI版 - キャラクタープロファイル管理")
            chars = self.searcher.characters if self.searcher else []
            self.profile_editor_page.refresh_data(chars)

    def _reload_all_into_search_page(self):
        """
        G1レース定義およびプロファイル定義を強制リロードして探索画面に一括反映する。
        """
        if not self.searcher:
            return
        self.searcher.reload_race_data()
        self.profile_manager.reload()
        self._apply_active_profile_to_searcher(show_toast=False)
        self._rebuild_exclude_profile_menu()
        self._update_combo_boxes()
        self._update_unload_action_state()

    def _rebuild_exclude_profile_menu(self):
        """メニューバーの「除外プロファイルの選択・切替」サブメニューを再構築する"""
        self.exclude_profile_menu.clear()
        prof_names = self.profile_manager.get_profile_names()
        active_name = self.profile_manager.active_exclude_profile

        group = QActionGroup(self.exclude_profile_menu)
        group.setExclusive(True)

        for name in prof_names:
            chars = self.profile_manager.get_profile(name)
            action = QAction(f"{name} ({len(chars)}人)", self.exclude_profile_menu)
            action.setCheckable(True)
            action.setChecked(name == active_name)
            action.triggered.connect(
                lambda checked=False, n=name: self._on_select_exclude_profile(n)
            )
            group.addAction(action)
            self.exclude_profile_menu.addAction(action)

        self.exclude_profile_menu.addSeparator()
        manage_action = QAction("プロファイル編集画面を開く...", self.exclude_profile_menu)
        manage_action.triggered.connect(lambda: self.switch_page(self.PAGE_PROFILE_EDITOR))
        self.exclude_profile_menu.addAction(manage_action)

    def _apply_active_profile_to_searcher(self, show_toast: bool = True):
        """ProfileManager の active_exclude_profile を Searcher に反映する"""
        if not self.searcher:
            return
        active_name = self.profile_manager.active_exclude_profile
        if active_name:
            chars = self.profile_manager.get_profile(active_name)
            self.searcher.set_excluded_characters(chars, profile_name=active_name)
            if show_toast:
                self.toast_manager.show_toast(
                    f"除外プロファイル「{active_name}」を適用しました ({len(self.searcher.excluded_chars)}人除外)",
                    duration=3000
                )
        else:
            self.searcher.clear_excluded_characters()

    def _on_select_exclude_profile(self, profile_name: str):
        """メニューから除外プロファイルが選択されたとき"""
        if not self.searcher:
            self.toast_manager.show_toast("初期化が完了していません", duration=3000)
            return
        self.profile_manager.reload()
        self.profile_manager.set_active_exclude_profile(profile_name)
        self._apply_active_profile_to_searcher(show_toast=True)
        self._rebuild_exclude_profile_menu()
        self._update_combo_boxes()
        self._update_unload_action_state()

    def _on_reload_exclude_profile(self):
        """現在の除外プロファイルをリロードする"""
        if not self.searcher:
            self.toast_manager.show_toast("初期化が完了していません", duration=3000)
            return
        self.profile_manager.reload()
        active_name = self.profile_manager.active_exclude_profile
        if not active_name:
            names = self.profile_manager.get_profile_names()
            if names:
                active_name = names[0]
                self.profile_manager.set_active_exclude_profile(active_name)

        self._apply_active_profile_to_searcher(show_toast=True)
        self._rebuild_exclude_profile_menu()
        self._update_combo_boxes()
        self._update_unload_action_state()

    def _on_unload_exclude_profile(self):
        """除外プロファイルをアンロードする"""
        if self.searcher:
            self.profile_manager.set_active_exclude_profile(None)
            self.searcher.clear_excluded_characters()
            self._rebuild_exclude_profile_menu()
            self._update_combo_boxes()
            self._update_unload_action_state()
            self.toast_manager.show_toast("除外プロファイルをアンロードしました", duration=3000)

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
            print_exception(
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

    def open_slot_selector_dialog(self, combo_box: QComboBox, row: int, col: int):
        """
        親・祖父母スロットの候補選択ダイアログを開く（従来のファイル選択ダイアログを置換）。
        """
        if not self.searcher:
            self.toast_manager.show_toast("初期化が完了していません", duration=3000)
            return

        self.profile_manager.reload()
        available_chars = self.searcher.get_available_characters()
        slot_names = {
            (0, 1): "親1",
            (2, 1): "親2",
            (0, 2): "祖1 (親1側)",
            (1, 2): "祖2 (親1側)",
            (2, 2): "祖3 (親2側)",
            (3, 2): "祖4 (親2側)",
        }
        slot_label = slot_names.get((row, col), f"スロット({row},{col})")

        current_data = combo_box.currentData()
        initial_selected = current_data if isinstance(current_data, list) else None

        dlg = SlotSelectorDialog(
            slot_label=slot_label,
            profile_manager=self.profile_manager,
            available_characters=available_chars,
            all_characters=self.searcher.characters,
            initial_selected=initial_selected,
            parent=self
        )
        dlg.openProfileEditorRequested.connect(
            lambda: self.switch_page(self.PAGE_PROFILE_EDITOR)
        )

        if dlg.exec() == SlotSelectorDialog.DialogCode.Accepted and dlg.result_selection:
            label, selected_list = dlg.result_selection
            if label == "CLEAR":
                combo_box.blockSignals(True)
                combo_box.setCurrentIndex(0)
                while combo_box.count() > len(self.base_characters):
                    combo_box.removeItem(combo_box.count() - 1)
                combo_box.blockSignals(False)
                self.update_submit_button_state()
                self.toast_manager.show_toast(
                    f"{slot_label} の候補絞り込みを解除しました", duration=2500
                )
            elif selected_list:
                combo_box.blockSignals(True)
                while combo_box.count() > len(self.base_characters):
                    combo_box.removeItem(combo_box.count() - 1)
                combo_box.addItem(label, selected_list)
                combo_box.setCurrentIndex(combo_box.count() - 1)
                combo_box.blockSignals(False)
                self.update_submit_button_state()
                self.toast_manager.show_toast(
                    f"{slot_label} に {len(selected_list)} 人の候補を設定しました", duration=3000
                )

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
        local_file = get_data_dir() / basename(FILE_PATH)
        sha_file = local_file.with_suffix(local_file.suffix + ".sha")
        update_result = UpdateResult(False)
        if not local_file.exists():
            self.toast_manager.show_toast("ローカルにファイルが存在しません \n GitHubから取得します", duration=3000)
            QApplication.processEvents()
            update_result = update_file(local_file, sha_file, force=True)
        else:
            update_result = update_file(local_file, sha_file)
        is_updated = bool(update_result)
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
        use_race_bonus = settings.get("use_race_bonus", False)
        self.race_bonus_action.blockSignals(True)
        self.race_bonus_action.setChecked(use_race_bonus)
        self.race_bonus_action.blockSignals(False)
        self.searcher.set_use_race_bonus(use_race_bonus)
        if is_updated or not cache_file.exists():
            self.toast_manager.show_toast("キャッシュを構築しています...", duration=2000)
            QApplication.processEvents()
            self.searcher.build_and_save_matrix(str(cache_file))
            self.searcher.load_matrix(str(cache_file))
        elif cache_file.exists():
            try:
                if not self.searcher.load_matrix(str(cache_file)):
                    self.toast_manager.show_toast("キャッシュ形式を更新しています...", duration=2000)
                    QApplication.processEvents()
                    self.searcher.build_and_save_matrix(str(cache_file))
                    self.searcher.load_matrix(str(cache_file))
            except Exception as e: # pylint: disable=broad-exception-caught
                self.toast_manager.show_toast(f"キャッシュの読み込み中にエラーが発生しました: {e}", duration=5000)
                return

        if update_result.updated_characters:
            names = "、".join(update_result.updated_characters)
            self.toast_manager.show_toast(
                f"相性データが更新されました:\n{names}",
                duration=4000
            )

        if update_result.added_characters:
            self._show_new_characters_toast(update_result.added_characters)

        self._finish_startup()

    def _show_new_characters_toast(self, added_characters: list):
        """新キャラクター追加時のトースト通知（プロファイルへの追加に対応）"""
        names = "、".join(added_characters)
        target_profile = (
            self.profile_manager.active_exclude_profile
            or (self.profile_manager.get_profile_names()[0] if self.profile_manager.get_profile_names() else "未所持・除外デフォルト")
        )

        def on_action(action: str):
            """on_action function"""
            if action == "除外プロファイルに追加":
                added_count = self.profile_manager.append_characters_to_profile(
                    target_profile, added_characters
                )
                self.profile_manager.set_active_exclude_profile(target_profile)
                self._apply_active_profile_to_searcher(show_toast=False)
                self._rebuild_exclude_profile_menu()
                self._update_combo_boxes()
                self._update_unload_action_state()
                self.toast_manager.show_toast(
                    f"プロファイル「{target_profile}」に {added_count} 名を追加し適用しました",
                    duration=3000
                )

        self.toast_manager.show_toast(
            f"新キャラクターが追加されました:\n{names}",
            duration=0,
            actions=["OK", "除外プロファイルに追加"],
            callback=on_action
        )

    def _on_race_bonus_toggled(self, checked: bool):
        """_on_race_bonus_toggled function"""
        if self.searcher:
            self.searcher.set_use_race_bonus(checked)
        save_settings({"use_race_bonus": checked})
        msg = "共通レースボーナス(+3点/G1)を有効化しました" if checked else "共通レースボーナスを無効化しました"
        self.toast_manager.show_toast(msg, duration=3000)

    def _update_unload_action_state(self):
        """_update_unload_action_state function"""
        has_excluded = bool(
            self.searcher and (
                len(self.searcher.excluded_chars) > 0
                or self.profile_manager.active_exclude_profile is not None
            )
        )
        self.unload_excl_action.setEnabled(has_excluded)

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
            available = self.searcher.get_available_characters()
            available_set = set(available)
            self.base_characters = ["未選択"] + available
            for (_, _), combo in self.combo_box_map.items():
                current_text = combo.currentText()
                current_data = combo.currentData()
                combo.blockSignals(True)
                combo.clear()
                combo.addItems(self.base_characters)
                if isinstance(current_data, list):
                    filtered_data = [c for c in current_data if c in available_set]
                    if filtered_data:
                        combo.addItem(current_text, filtered_data)
                        combo.setCurrentIndex(combo.count() - 1)
                elif current_text in self.base_characters:
                    combo.setCurrentText(current_text)
                combo.blockSignals(False)
            self.update_submit_button_state()

    def _finish_startup(self):
        """起動時のプロファイル反映とメニュー・コンボボックス初期化"""
        self.profile_manager.reload()
        self._apply_active_profile_to_searcher(show_toast=True)
        self._rebuild_exclude_profile_menu()
        self._update_combo_boxes()
        self._update_unload_action_state()
