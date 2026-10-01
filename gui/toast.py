"""Toast notification widget and notification queue manager."""

from PySide6.QtCore import (
    Qt, QPoint, QPropertyAnimation, Signal, QTimer,
    QEasingCurve, QAbstractAnimation
)
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton
)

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
        # self.label.setWordWrap(True)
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
