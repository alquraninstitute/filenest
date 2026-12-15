"""MEEM ONLINE ACADEMY branding: navy / gold / cream."""
NAVY = "#092B4D"
NAVY2 = "#174875"
GOLD = "#E8B84E"
LIGHT_GOLD = "#F7D889"
CREAM = "#FBFAF6"
TEXT = "#172B43"
WHITE = "#FFFFFF"

LIGHT_QSS = f"""
QMainWindow, QWidget {{ background: {CREAM}; color: {TEXT};
  font-family: "Segoe UI", Arial; font-size: 13px; }}
QFrame#sidebar {{ background: {NAVY}; }}
QFrame#header {{ background: {NAVY}; }}
QLabel#brandName {{ color: {GOLD}; font-size: 19px; font-weight: bold; }}
QLabel#brandTag {{ color: {LIGHT_GOLD}; font-size: 11px; }}
QLabel#pageTitle {{ color: {NAVY}; font-size: 20px; font-weight: bold; }}
QLabel#cardValue {{ color: {NAVY}; font-size: 22px; font-weight: bold; }}
QLabel#cardLabel {{ color: {NAVY2}; font-size: 12px; }}
QFrame.card {{ background: {WHITE}; border: 1px solid #E8DFC8; border-radius: 10px; }}
QPushButton {{ background: {NAVY}; color: {WHITE}; border: none;
  border-radius: 7px; padding: 7px 14px; }}
QPushButton:hover {{ background: {NAVY2}; }}
QPushButton:disabled {{ background: #9AA9B8; }}
QPushButton.gold {{ background: {GOLD}; color: {NAVY}; font-weight: bold; }}
QPushButton.gold:hover {{ background: {LIGHT_GOLD}; }}
QPushButton.nav {{ background: transparent; color: {CREAM}; text-align: left;
  padding: 9px 14px; border-radius: 7px; font-size: 13px; }}
QPushButton.nav:hover {{ background: {NAVY2}; }}
QPushButton.nav:checked {{ background: {GOLD}; color: {NAVY}; font-weight: bold; }}
QLineEdit, QComboBox, QSpinBox, QDateEdit {{ background: {WHITE};
  border: 1px solid #C9D2DE; border-radius: 6px; padding: 5px 8px; }}
QTableWidget {{ background: {WHITE}; gridline-color: #E8DFC8;
  selection-background-color: {LIGHT_GOLD}; selection-color: {TEXT}; }}
QHeaderView::section {{ background: {NAVY}; color: {LIGHT_GOLD};
  padding: 6px; border: none; font-weight: bold; }}
QProgressBar {{ border: 1px solid #C9D2DE; border-radius: 6px; background: {WHITE};
  text-align: center; height: 18px; }}
QProgressBar::chunk {{ background: {GOLD}; border-radius: 5px; }}
QGroupBox {{ border: 1px solid #E8DFC8; border-radius: 9px; margin-top: 10px;
  padding-top: 8px; font-weight: bold; color: {NAVY}; }}
QFrame.stepCard {{ background: {WHITE}; border: 1px solid #E8DFC8;
  border-radius: 12px; }}
QLabel.stepTitle {{ color: {NAVY}; font-size: 17px; font-weight: bold; }}
QLabel.stepDesc {{ color: {NAVY2}; font-size: 13px; }}
QLabel.pathLabel {{ color: {TEXT}; font-size: 13px; font-weight: bold;
  background: {CREAM}; border: 1px dashed #C9D2DE; border-radius: 7px;
  padding: 8px 10px; }}
QLabel.countLabel {{ color: {NAVY}; font-size: 15px; font-weight: bold; }}
QPushButton.big {{ font-size: 15px; font-weight: bold; padding: 13px 22px;
  border-radius: 9px; }}
QPushButton.bigGold {{ background: {GOLD}; color: {NAVY}; font-size: 16px;
  font-weight: bold; padding: 14px 26px; border-radius: 9px; }}
QPushButton.bigGold:hover {{ background: {LIGHT_GOLD}; }}
QPushButton.typeBtn {{ background: {CREAM}; color: {NAVY};
  border: 2px solid #C9D2DE; border-radius: 10px; padding: 10px 6px;
  font-size: 15px; font-weight: bold; }}
QPushButton.typeBtn:hover {{ border-color: {GOLD}; }}
QPushButton.typeBtn:checked {{ background: {GOLD}; color: {NAVY};
  border: 2px solid {NAVY}; }}
QCheckBox {{ font-size: 13px; spacing: 7px; }}
"""

DARK_QSS = LIGHT_QSS.replace(CREAM, "#0E2238").replace(WHITE, "#16334F") \
    .replace(TEXT, "#F2EEDF").replace("#E8DFC8", "#2A4A6B") \
    .replace("#C9D2DE", "#2A4A6B")
