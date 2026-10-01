"""Main application window for UmaSearch."""

import sys
from os.path import basename
from pathlib import Path as P
from typing import List, Dict
from traceback import print_exception

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QGridLayout, QScrollArea,
    QPushButton, QSizePolicy, QLabel, QHBoxLayout, QComboBox,
    QFileDialog, QStyle, QSpinBox, QCheckBox, QAbstractSpinBox
)

from core.constants import FILE_PATH
from core.puzzle import PuzzleStructure
from core.storage import (
    get_data_dir, _get_cache_file, load_settings, save_settings, update_file,
    UpdateResult
)
from core.searcher import CompatibilitySearcher
from gui.theme import get_global_stylesheet
from gui.layout import AnimatedFlowLayout
from gui.widgets import ClickableBox, LightboxOverlay
from gui.toast import ToastManager
from gui.stream import EmittingStream
from gui.worker import SearchWorker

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

        menu_bar = self.menuBar()

        options_menu = menu_bar.addMenu("オプション")
        self.reload_excl_action = QAction("除外ファイルのリロード", self)
        self.reload_excl_action.triggered.connect(self._on_reload_exclude_file)
        options_menu.addAction(self.reload_excl_action)

        self.unload_excl_action = QAction("アンロード", self)
        self.unload_excl_action.setCheckable(True)
        self.unload_excl_action.setChecked(False)
        self.unload_excl_action.setEnabled(False)
        self.unload_excl_action.triggered.connect(self._on_unload_exclude_file)
        options_menu.addAction(self.unload_excl_action)

        self.create_excl_action = QAction("除外ファイルの新規作成", self)
        self.create_excl_action.triggered.connect(self.create_default_exclusion_file)
        options_menu.addAction(self.create_excl_action)

        options_menu.addSeparator()

        self.race_bonus_action = QAction("共通レースボーナス(+3点/G1)を考慮する", self)
        self.race_bonus_action.setCheckable(True)
        self.race_bonus_action.toggled.connect(self._on_race_bonus_toggled)
        options_menu.addAction(self.race_bonus_action)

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
                    file_name = basename(file_path)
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
            self._show_new_characters_toast(
                update_result.added_characters,
                settings.get("last_exclude_path")
            )

        self._finish_startup(settings)

    def _show_new_characters_toast(self, added_characters: list, last_exclude_path: str):
        """_show_new_characters_toast function"""
        has_valid_exclude_file = bool(
            last_exclude_path and P(last_exclude_path).exists()
        )
        actions = ["OK", "キャラクターを除外する"] if has_valid_exclude_file else ["OK"]
        names = "、".join(added_characters)

        def on_action(action: str):
            """on_action function"""
            if action == "キャラクターを除外する":
                self._append_to_exclude_file(last_exclude_path, added_characters)

        self.toast_manager.show_toast(
            f"新キャラクターが追加されました:\n{names}",
            duration=0,
            actions=actions,
            callback=on_action
        )

    def _append_to_exclude_file(self, file_path: str, characters: list):
        """_append_to_exclude_file function"""
        try:
            p = P(file_path)
            content = p.read_text(encoding="utf-8") if p.exists() else ""
            existing_chars = {c.strip() for c in content.split(',') if c.strip()}
            to_add = [c for c in characters if c not in existing_chars]

            if not to_add:
                self.toast_manager.show_toast("既に対象キャラクターは除外されています", duration=3000)
                return

            stripped = content.rstrip()
            if not stripped:
                new_content = ",\n".join(to_add) + "\n"
            else:
                sep = ",\n" if not stripped.endswith(",") else "\n"
                new_content = stripped + sep + ",\n".join(to_add) + "\n"

            p.write_text(new_content, encoding="utf-8")

            if self.searcher and self.searcher.load_excluded_characters(str(p)):
                save_settings({"last_exclude_path": self.searcher.last_exclude_file_path})
                self._update_combo_boxes()
                self._update_unload_action_state()
                self._reset_all_combos()
                self.toast_manager.show_toast(
                    f"除外ファイルに追記しました: {len(to_add)}名",
                    duration=3000
                )
        except Exception as e: # pylint: disable=broad-exception-caught
            self.toast_manager.show_toast(f"追記中にエラーが発生しました: {e}", duration=4000)

    def _on_race_bonus_toggled(self, checked: bool):
        """_on_race_bonus_toggled function"""
        if self.searcher:
            self.searcher.set_use_race_bonus(checked)
        save_settings({"use_race_bonus": checked})
        msg = "共通レースボーナス(+3点/G1)を有効化しました" if checked else "共通レースボーナスを無効化しました"
        self.toast_manager.show_toast(msg, duration=3000)

    def _update_unload_action_state(self):
        """_update_unload_action_state function"""
        has_excluded = bool(self.searcher and len(self.searcher.excluded_chars) > 0)
        self.unload_excl_action.setEnabled(has_excluded)
        if not has_excluded:
            self.unload_excl_action.setChecked(False)

    def _on_reload_exclude_file(self):
        """_on_reload_exclude_file function"""
        if not self.searcher:
            self.toast_manager.show_toast("初期化が完了していません", duration=3000)
            return
        file_path, _ = QFileDialog.getOpenFileName(
            self, "除外ファイルを選択", "", "Text Files (*.txt);;All Files (*)",
            options=QFileDialog.Option.DontUseNativeDialog
        )
        if file_path:
            if self.searcher.load_excluded_characters(file_path):
                save_settings({"last_exclude_path": self.searcher.last_exclude_file_path})
                self._update_combo_boxes()
                self._update_unload_action_state()
                self.toast_manager.show_toast(
                    f"除外ファイルを読み込みました: {len(self.searcher.excluded_chars)}人", duration=3000
                )
            else:
                self.toast_manager.show_toast("除外ファイルの読み込みに失敗しました", duration=3000)
        self._reset_all_combos()

    def _on_unload_exclude_file(self):
        """_on_unload_exclude_file function"""
        if self.searcher:
            self.searcher.excluded_chars.clear()
            self.searcher.last_exclude_file_path = None
            save_settings({"last_exclude_path": None})
            self._update_combo_boxes()
            self._update_unload_action_state()
            self.toast_manager.show_toast("除外ファイルをアンロードしました", duration=3000)
        self._reset_all_combos()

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
        self._update_unload_action_state()
        last_exclude_path = settings.get("last_exclude_path")
        if last_exclude_path and P(last_exclude_path).exists():
            def handle_action(action):
                """handle_action function"""
                if action == "はい":
                    if self.searcher and self.searcher.load_excluded_characters(last_exclude_path):
                        save_settings({"last_exclude_path": self.searcher.last_exclude_file_path})
                        self._update_combo_boxes()
                        self._update_unload_action_state()
                else:
                    self._prompt_exclude_file()
                self._reset_all_combos()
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
                        self._update_unload_action_state()
                    else:
                        self.toast_manager.show_toast("除外ファイルの読み込みに失敗しました", duration=3000)
            self._reset_all_combos()
        self.toast_manager.show_toast(
            "除外キャラクターファイル(TXT)を指定しますか？ (任意)",
            duration=0,
            actions=["ファイルを選択", "スキップ"],
            callback=handle_action
        )
