"""Custom flow layout with animation support."""

from PySide6.QtCore import Qt, QRect, QSize, QPoint, QPropertyAnimation, QEasingCurve
from PySide6.QtWidgets import QLayout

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
