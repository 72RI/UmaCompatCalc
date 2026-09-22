"""Standard output and error stream redirection to Qt signals."""

from PySide6.QtCore import QObject, Signal

class EmittingStream(QObject):
    """EmittingStream Class"""
    textWritten = Signal(str)

    def __init__(self, parent=None):
        """__init__ function"""
        super().__init__(parent)
        self._buffer = ""

    def write(self, text: str):
        """write function"""
        if not text:
            return

        self._buffer += text
        if '\n' in self._buffer or len(self._buffer) > 200:
            lines = self._buffer.splitlines(keepends=True)
            for line in lines:
                stripped = line.strip()
                if stripped:
                    self.textWritten.emit(stripped)
            self._buffer = lines[-1] if not lines[-1].endswith('\n') else ""

    def flush(self):
        """flush function"""
        if self._buffer.strip():
            self.textWritten.emit(self._buffer.strip())
            self._buffer = ""
