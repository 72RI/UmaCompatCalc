# pylint: disable=invalid-name
"""Custom widgets for result presentation and popup lightbox."""

from PySide6.QtCore import Qt, Signal, QPropertyAnimation
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QWidget, QGridLayout, QLabel, QVBoxLayout,
    QFrame, QPushButton, QGraphicsOpacityEffect
)

from core.i18n import tr, tr_chara
from core.puzzle import PuzzleStructure


class ResultGridWidget(QWidget):
    """ResultGridWidget Class"""

    def __init__(self, data_dict, is_thumbnail=True, parent=None):
        """__init__ function"""
        super().__init__(parent)
        self.data_dict = dict(data_dict)
        self.cell_labels = {}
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
                    val = self.data_dict.get((row, col), "")
                    label = QLabel(tr_chara(val) if val else "")
                    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                    if val:
                        label.setProperty("is_grid_cell", True)
                    else:
                        label.setProperty("is_grid_cell_empty", True)
                    self.cell_labels[(row, col)] = (label, val)
                    grid.addWidget(label, row, col)
                else:
                    spacer = QWidget()
                    grid.addWidget(spacer, row, col)

    def retranslate_ui(self):
        """表示中のキャラクター名を現在の言語に更新する"""
        for label, val in self.cell_labels.values():
            label.setText(tr_chara(val) if val else "")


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
        self.title_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(self.title_label)
        self.grid_widget = ResultGridWidget(result_data, is_thumbnail=True)
        self.grid_widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(self.grid_widget)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, event):
        """mousePressEvent function"""
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.title, self.result_data)
        super().mousePressEvent(event)

    def retranslate_ui(self):
        """内部グリッドのキャラクター表示名を現在の言語に更新する"""
        self.grid_widget.retranslate_ui()


class LightboxOverlay(QWidget):
    """LightboxOverlay Class"""

    def __init__(self, parent=None):
        """__init__ function"""
        super().__init__(parent)
        self.hide()
        self._last_title = ""
        self._current_large_grid = None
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
        self.title_label = QLabel(tr("lightbox.title_default"))
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title_label.setObjectName("PopupTitle")
        self.popup_layout.addWidget(self.title_label)
        self.grid_container = QVBoxLayout()
        self.popup_layout.addLayout(self.grid_container)
        self.close_btn = QPushButton(tr("lightbox.close"))
        self.close_btn.setFixedSize(100, 40)
        self.close_btn.setObjectName("PopupCloseBtn")
        self.close_btn.clicked.connect(self.hide_popup) # pylint: disable=no-member
        self.popup_layout.addWidget(self.close_btn, alignment=Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(self.popup_box)
        self._is_closing = False

    def paintEvent(self, _event):
        """paintEvent function"""
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 160))

    def mousePressEvent(self, event):
        """mousePressEvent function"""
        if not self.popup_box.geometry().contains(event.position().toPoint()):
            self.hide_popup()
        super().mousePressEvent(event)

    def show_popup(self, title, result_data):
        """show_popup function"""
        self._last_title = title
        self.title_label.setText(tr("lightbox.title_detail", title=title))
        self.close_btn.setText(tr("lightbox.close"))
        while self.grid_container.count():
            item = self.grid_container.takeAt(0)
            widget = item.widget() if item else None
            if widget:
                widget.deleteLater()
        large_grid = ResultGridWidget(result_data, is_thumbnail=False)
        self._current_large_grid = large_grid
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

    def retranslate_ui(self):
        """言語切替時にライトボックスのテキストを更新する"""
        self.close_btn.setText(tr("lightbox.close"))
        if self._last_title:
            self.title_label.setText(tr("lightbox.title_detail", title=self._last_title))
        else:
            self.title_label.setText(tr("lightbox.title_default"))
        if self._current_large_grid is not None:
            self._current_large_grid.retranslate_ui()
