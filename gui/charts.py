"""Simple navy/gold bar chart widget (no external chart library needed)."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from .theme import GOLD, NAVY, NAVY2


class BarChart(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.data = []          # [(label, value, display)]
        self.setMinimumHeight(190)

    def set_data(self, data):
        self.data = list(data)[:10]
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        if not self.data:
            p.setPen(QColor(NAVY2))
            p.drawText(self.rect(), Qt.AlignCenter,
                       "Scan a folder to see storage charts here.")
            return
        max_v = max(v for _, v, _ in self.data) or 1
        label_w, value_w = 150, 110
        bar_area = max(w - label_w - value_w - 24, 60)
        row_h = max((h - 16) // len(self.data), 18)
        y = 8
        for i, (label, value, display) in enumerate(self.data):
            p.setPen(QColor(NAVY))
            p.drawText(4, y, label_w - 8, row_h, Qt.AlignVCenter | Qt.AlignRight,
                       str(label)[:26])
            bw = int(bar_area * value / max_v)
            p.setBrush(QColor(GOLD if i % 2 == 0 else NAVY2))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(label_w, y + 3, max(bw, 3), row_h - 7, 4, 4)
            p.setPen(QColor(NAVY))
            p.drawText(label_w + bw + 8, y, value_w, row_h, Qt.AlignVCenter, display)
            y += row_h
