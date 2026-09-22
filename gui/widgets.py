"""Custom widgets for result presentation and popup lightbox."""

from PySide6.QtCore import Qt, Signal, QPropertyAnimation
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QWidget, QGridLayout, QLabel, QVBoxLayout,
    QFrame, QPushButton, QGraphicsOpacityEffect
)

from core.puzzle import PuzzleStructure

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
