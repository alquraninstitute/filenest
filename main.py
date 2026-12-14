"""FileNest — Smart File Organizer & Drive Manager.
Developed by MEEM ONLINE ACADEMY. Organize Everything. Find Anything."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPixmap
from PySide6.QtWidgets import QApplication, QSplashScreen

from gui.main_window import MainWindow


def make_splash():
    pix = QPixmap(640, 400)
    pix.fill(QColor("#092B4D"))
    from PySide6.QtGui import QPainter
    p = QPainter(pix)
    p.setPen(QColor("#E8B84E"))
    f=QFont("Segoe UI",40); f.setBold(True); p.setFont(f)
    p.drawText(pix.rect().adjusted(0, -110, 0, 0), Qt.AlignCenter, "FileNest")
    p.setPen(QColor("#F7D889"))
    f=QFont("Segoe UI",14); f.setBold(True); p.setFont(f)
    p.drawText(pix.rect().adjusted(0, -30, 0, 0), Qt.AlignCenter, "SMART FILE ORGANIZER")
    p.setPen(QColor("#FBFAF6"))
    p.setFont(QFont("Segoe UI", 13))
    p.drawText(pix.rect().adjusted(0, 30, 0, 0), Qt.AlignCenter, "By MEEM ONLINE ACADEMY")
    f=QFont("Segoe UI",12); f.setItalic(True); p.setFont(f)
    p.drawText(pix.rect().adjusted(0, 90, 0, 0), Qt.AlignCenter,
               "Organize Everything. Find Anything.")
    p.setPen(QColor("#E8B84E"))
    p.drawRect(10, 10, 619, 379)
    p.end()
    return QSplashScreen(pix)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("FileNest")
    app.setOrganizationName("MEEM ONLINE ACADEMY")
    icon = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "icon.png")
    if os.path.exists(icon):
        app.setWindowIcon(QIcon(icon))
    splash = make_splash()
    splash.show()
    app.processEvents()
    window = MainWindow()
    window.show()
    splash.finish(window)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
