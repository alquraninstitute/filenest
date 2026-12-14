"""FileNest main window — FileNest by MEEM ONLINE ACADEMY."""
import json
import os
import subprocess
import sys
import time
from collections import Counter, defaultdict

from PySide6.QtCore import QObject, Qt, QThread, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDateEdit, QFileDialog, QFrame, QGroupBox, QHBoxLayout,
    QHeaderView, QInputDialog, QLabel, QLineEdit, QListWidget, QMainWindow,
    QMessageBox, QProgressBar, QPushButton, QRadioButton, QSpinBox, QStackedWidget,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from core.classifier import DEFAULT_CATEGORIES
from core.database import Database, app_data_dir
from core.drives import human_size, list_drives
from core.duplicates import find_duplicates
from core.organizer import Organizer, build_plan, check_space, undo_operation
from core.reports import summarize, write_report
from core.safety import is_protected, path_conflicts
from core.scanner import Scanner
from .charts import BarChart
from .theme import DARK_QSS, LIGHT_QSS

APP_NAME = "FileNest"
APP_VERSION = "1.0.0"
TAGLINE = "Organize Everything. Find Anything."


class Worker(QObject):
    progress = Signal(dict)
    finished = Signal(dict)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        try:
            result = self.fn(lambda d: self.progress.emit(d))
        except Exception as exc:  # surfaced to UI, never crash
            result = {"ok": False, "error": str(exc)}
        self.finished.emit(result if isinstance(result, dict) else {"result": result})


def _btn(text, gold=False):
    b = QPushButton(text)
    if gold:
        b.setProperty("class", "gold")
    return b


def _table(headers):
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
    t.horizontalHeader().setStretchLastSection(True)
    t.setEditTriggers(QTableWidget.NoEditTriggers)
    t.setAlternatingRowColors(True)
    return t


def _set_row(table, row, values, checkable=False, checked=True):
    for col, val in enumerate(values):
        item = QTableWidgetItem(str(val))
        if col == 0 and checkable:
            item.setCheckState(Qt.Checked if checked else Qt.Unchecked)
        table.setItem(row, col, item)


class MainWindow(QMainWindow):
    PAGES = ["Dashboard", "Scan Folder", "Scan Drive", "File Organizer",
             "File Search", "Duplicate Finder", "Storage Analyzer",
             "Custom Extensions", "History & Reports", "Settings", "About FileNest"]

    def __init__(self):
        super().__init__()
        self.setWindowTitle("FileNest by MEEM ONLINE ACADEMY")
        self.resize(1240, 800)
        icon = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "assets", "icon.png")
        if os.path.exists(icon):
            self.setWindowIcon(QIcon(icon))
        self.db = Database()
        self.entries = []
        self.plan = []
        self.sources = []
        self.scanner = None
        self.organizer = None
        self._thread = None
        self._worker = None
        self.last_result = {}
        self._build_ui()
        self._apply_settings()
        self._check_recovery()

    # ------------------------------------------------------------------ UI
    def _build_ui(self):
        root = QWidget()
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(232)
        side = QVBoxLayout(sidebar)
        brand = QLabel("FileNest")
        brand.setObjectName("brandName")
        sub = QLabel("by MEEM ONLINE ACADEMY\nLearn • Create • Innovate")
        sub.setObjectName("brandTag")
        side.addWidget(brand)
        side.addWidget(sub)
        side.addSpacing(14)
        self.nav_buttons = []
        for i, name in enumerate(self.PAGES):
            b = QPushButton(name)
            b.setProperty("class", "nav")
            b.setCheckable(True)
            b.clicked.connect(lambda _c=False, idx=i: self._goto(idx))
            side.addWidget(b)
            self.nav_buttons.append(b)
        side.addStretch()
        foot = QLabel("A Product by\nMEEM ONLINE ACADEMY")
        foot.setObjectName("brandTag")
        side.addWidget(foot)
        layout.addWidget(sidebar)

        right = QVBoxLayout()
        right.setContentsMargins(18, 14, 18, 10)
        self.page_title = QLabel("Dashboard")
        self.page_title.setObjectName("pageTitle")
        right.addWidget(self.page_title)
        self.stack = QStackedWidget()
        self.stack.addWidget(self._dashboard_page())
        self.stack.addWidget(self._scan_page())
        self.stack.addWidget(self._drive_page())
        self.stack.addWidget(self._organizer_page())
        self.stack.addWidget(self._search_page())
        self.stack.addWidget(self._duplicate_page())
        self.stack.addWidget(self._storage_page())
        self.stack.addWidget(self._custom_page())
        self.stack.addWidget(self._history_page())
        self.stack.addWidget(self._settings_page())
        self.stack.addWidget(self._about_page())
        right.addWidget(self.stack, 1)
        self.status_label = QLabel("Ready. " + TAGLINE)
        right.addWidget(self.status_label)
        layout.addLayout(right, 1)
        self.setCentralWidget(root)
        self._goto(0)

    def _goto(self, idx):
        self.stack.setCurrentIndex(idx)
        self.page_title.setText(self.PAGES[idx])
        for i, b in enumerate(self.nav_buttons):
            b.setChecked(i == idx)
        if idx == 0:
            self._refresh_dashboard()
        elif idx == 2:
            self._refresh_drives()
        elif idx == 3:
            self._refresh_preview()
        elif idx == 6:
            self._refresh_storage()
        elif idx == 7:
            self._refresh_custom()
        elif idx == 8:
            self._refresh_history()

    def _status(self, text):
        self.status_label.setText(text)

    def _card(self, label):
        frame = QFrame()
        frame.setProperty("class", "card")
        lay = QVBoxLayout(frame)
        value = QLabel("0")
        value.setObjectName("cardValue")
        lab = QLabel(label)
        lab.setObjectName("cardLabel")
        lay.addWidget(value)
        lay.addWidget(lab)
        return frame, value

    # ------------------------------------------------------------ Dashboard
    def _dashboard_page(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        head = QLabel("FileNest — Smart File Organizer\n"
                      "Developed by MEEM ONLINE ACADEMY")
        head.setStyleSheet("font-size:15px; font-weight:bold;")
        lay.addWidget(head)
        row = QHBoxLayout()
        self.card_files_frame, self.card_files = self._card("Total files scanned")
        self.card_size_frame, self.card_size = self._card("Total storage size")
        self.card_cats_frame, self.card_cats = self._card("Categories found")
        self.card_unknown_frame, self.card_unknown = self._card("Unknown extensions")
        for f in (self.card_files_frame, self.card_size_frame,
                  self.card_cats_frame, self.card_unknown_frame):
            row.addWidget(f)
        lay.addLayout(row)
        self.dash_chart = BarChart()
        lay.addWidget(QLabel("Storage by category"))
        lay.addWidget(self.dash_chart)
        btns = QHBoxLayout()
        scan_btn = _btn("Scan a Folder", gold=True)
        scan_btn.clicked.connect(lambda: self._goto(1))
        drive_btn = _btn("Scan a Drive")
        drive_btn.clicked.connect(lambda: self._goto(2))
        org_btn = _btn("Open File Organizer")
        org_btn.clicked.connect(lambda: self._goto(3))
        btns.addWidget(scan_btn)
        btns.addWidget(drive_btn)
        btns.addWidget(org_btn)
        btns.addStretch()
        lay.addLayout(btns)
        lay.addStretch()
        return page

    def _refresh_dashboard(self):
        self.card_files.setText(f"{len(self.entries):,}")
        self.card_size.setText(human_size(sum(e['size'] for e in self.entries)))
        cats = Counter(e["category"] for e in self.entries)
        self.card_cats.setText(str(len(cats)))
        self.card_unknown.setText(str(len({e['ext'] for e in self.entries
                                            if e['category'].startswith('Other')})))
        sizes = defaultdict(int)
        for e in self.entries:
            sizes[e["category"]] += e["size"]
        self.dash_chart.set_data([(k, v, human_size(v)) for k, v in
                                  sorted(sizes.items(), key=lambda kv: -kv[1])])

    # ----------------------------------------------------------------- Scan
    def _scan_page(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.addWidget(QLabel("Source folders (one or many — internal, external, USB):"))
        self.source_list = QListWidget()
        self.source_list.setMaximumHeight(110)
        lay.addWidget(self.source_list)
        row = QHBoxLayout()
        add = _btn("Add Folder…")
        add.clicked.connect(self._add_source)
        add_drive = _btn("Add Whole Drive…")
        add_drive.clicked.connect(lambda: self._goto(2))
        remove = _btn("Remove Selected")
        remove.clicked.connect(self._remove_source)
        row.addWidget(add)
        row.addWidget(add_drive)
        row.addWidget(remove)
        row.addStretch()
        lay.addLayout(row)

        dest_row = QHBoxLayout()
        dest_row.addWidget(QLabel("Destination folder:"))
        self.dest_edit = QLineEdit()
        self.dest_edit.setPlaceholderText("e.g. D:\\Organized_Files")
        browse = _btn("Browse…")
        browse.clicked.connect(self._browse_dest)
        new_dest = _btn("Create New…")
        new_dest.clicked.connect(self._create_dest)
        dest_row.addWidget(self.dest_edit, 1)
        dest_row.addWidget(browse)
        dest_row.addWidget(new_dest)
        lay.addLayout(dest_row)

        opts = QGroupBox("Organization options")
        ol = QHBoxLayout(opts)
        self.structure_category = QRadioButton("Category-wise (CDR, PSD, Images…)")
        self.structure_extension = QRadioButton("Extension-wise (CDR, PSD, JPG, MP4…)")
        self.structure_category.setChecked(True)
        self.mode_copy = QRadioButton("COPY (default, originals stay)")
        self.mode_move = QRadioButton("MOVE (originals move)")
        self.mode_copy.setChecked(True)
        self.verify_check = QCheckBox("Verify copies (SHA-256)")
        self.verify_check.setChecked(True)
        for w in (self.structure_category, self.structure_extension,
                  self.mode_copy, self.mode_move, self.verify_check):
            ol.addWidget(w)
        lay.addWidget(opts)

        controls = QHBoxLayout()
        self.scan_btn = _btn("Start Scan", gold=True)
        self.scan_btn.clicked.connect(self._start_scan)
        self.pause_btn = _btn("Pause")
        self.pause_btn.clicked.connect(self._pause_resume)
        self.cancel_btn = _btn("Cancel")
        self.cancel_btn.clicked.connect(self._cancel_scan)
        self.pause_btn.setEnabled(False)
        self.cancel_btn.setEnabled(False)
        controls.addWidget(self.scan_btn)
        controls.addWidget(self.pause_btn)
        controls.addWidget(self.cancel_btn)
        controls.addStretch()
        lay.addLayout(controls)

        self.scan_progress = QProgressBar()
        self.scan_progress.setRange(0, 0)
        self.scan_progress.setVisible(False)
        lay.addWidget(self.scan_progress)
        self.scan_info = QLabel("No scan yet. Select a source folder and press Start Scan.")
        self.scan_info.setWordWrap(True)
        lay.addWidget(self.scan_info)
        lay.addStretch()
        return page

    def _add_source(self):
        folder = QFileDialog.getExistingDirectory(self, "Select source folder")
        if folder:
            self._add_source_path(folder)

    def _add_source_path(self, folder):
        if folder in self.sources:
            return
        if is_protected(folder):
            QMessageBox.warning(self, "Protected location",
                                f"{folder} is a protected system location.\n"
                                "FileNest will not organize system folders by default.")
            return
        self.sources.append(folder)
        self.source_list.addItem(folder)

    def _remove_source(self):
        row = self.source_list.currentRow()
        if row >= 0:
            self.source_list.takeItem(row)
            del self.sources[row]

    def _browse_dest(self):
        folder = QFileDialog.getExistingDirectory(self, "Select destination folder")
        if folder:
            self.dest_edit.setText(folder)

    def _create_dest(self):
        folder = QFileDialog.getExistingDirectory(self, "Select parent folder")
        if not folder:
            return
        name, ok = QInputDialog.getText(self, "New destination folder",
                                        "Folder name:", text="Organized_Files")
        if ok and name.strip():
            path = os.path.join(folder, name.strip())
            os.makedirs(path, exist_ok=True)
            self.dest_edit.setText(path)

    def _structure(self):
        return "extension" if self.structure_extension.isChecked() else "category"

    def _mode(self):
        return "move" if self.mode_move.isChecked() else "copy"

    def _run_worker(self, fn, on_progress, on_finished):
        self._thread = QThread()
        self._worker = Worker(fn)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(on_progress)
        self._worker.finished.connect(on_finished)
        self._worker.finished.connect(self._thread.quit)
        self._thread.start()

    def _start_scan(self):
        if not self.sources:
            QMessageBox.information(self, "FileNest", "Please add at least one source folder.")
            return
        dest = self.dest_edit.text().strip()
        warnings = [w for w in path_conflicts(self.sources, dest or "x")
                    if "Protected" in w or "same as source" in w]
        if warnings:
            QMessageBox.warning(self, "Safety check", "\n".join(warnings))
            return
        exclude = [dest] if dest else []
        self.scanner = Scanner(self.sources, exclude_dirs=exclude,
                               custom=self.db.custom_map())
        self.scan_btn.setEnabled(False)
        self.pause_btn.setEnabled(True)
        self.cancel_btn.setEnabled(True)
        self.scan_progress.setVisible(True)
        self._status("Scanning…")
        self._run_worker(lambda cb: self.scanner.run(cb),
                         self._scan_progress, self._scan_done)

    def _scan_progress(self, d):
        self.scan_info.setText(
            f"Files: {d['files']:,}   Folders: {d['folders']:,}   "
            f"Size: {human_size(d['total_size'])}   Errors: {d['errors']}   "
            f"Speed: {d['speed']:,.0f} files/sec   Elapsed: {d['elapsed']:.0f}s\n"
            f"Current: {d['current']}")

    def _scan_done(self, result):
        self.entries = result.get("entries", [])
        self.plan = []
        self.scan_btn.setEnabled(True)
        self.pause_btn.setEnabled(False)
        self.cancel_btn.setEnabled(False)
        self.scan_progress.setVisible(False)
        msg = (f"Scan {'cancelled' if result.get('cancelled') else 'complete'}: "
               f"{len(self.entries):,} files, {human_size(result.get('total_size', 0))}, "
               f"{result.get('folders', 0):,} folders, {len(result.get('errors', []))} errors. "
               "Open File Organizer to preview.")
        self.scan_info.setText(msg)
        self._status(msg)
        self._refresh_dashboard()

    def _pause_resume(self):
        target = self.scanner or self.organizer
        if not target:
            return
        if target.pause_event.is_set():
            target.resume()
            self.pause_btn.setText("Pause")
        else:
            target.pause()
            self.pause_btn.setText("Resume")

    def _cancel_scan(self):
        if self.scanner:
            self.scanner.cancel()
        if self.organizer:
            self.organizer.cancel()

    # ---------------------------------------------------------------- Drive
    def _drive_page(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.addWidget(QLabel("Connected drives — internal, external HDD/SSD, USB, memory cards:"))
        self.drive_table = _table(["Drive", "Name", "Type", "Filesystem",
                                   "Capacity", "Used", "Free"])
        lay.addWidget(self.drive_table)
        row = QHBoxLayout()
        refresh = _btn("Refresh Drives")
        refresh.clicked.connect(self._refresh_drives)
        use = _btn("Scan Selected Drive", gold=True)
        use.clicked.connect(self._use_drive)
        row.addWidget(refresh)
        row.addWidget(use)
        row.addStretch()
        lay.addLayout(row)
        self.drive_info = QLabel("Tip: COPY mode is safest for external drives. "
                                 "If a drive disconnects during work, FileNest stops safely "
                                 "and keeps a transaction log so you can resume after reconnecting.")
        self.drive_info.setWordWrap(True)
        lay.addWidget(self.drive_info)
        return page

    def _refresh_drives(self):
        self.drives = list_drives()
        self.drive_table.setRowCount(len(self.drives))
        for i, d in enumerate(self.drives):
            _set_row(self.drive_table, i,
                     [d["root"], d["name"], d["type"], d["filesystem"] or "-",
                      human_size(d["total"]), human_size(d["used"]), human_size(d["free"])])

    def _use_drive(self):
        row = self.drive_table.currentRow()
        if row < 0 or row >= len(getattr(self, "drives", [])):
            QMessageBox.information(self, "FileNest", "Please select a drive first.")
            return
        root = self.drives[row]["root"]
        if not os.path.exists(root):
            QMessageBox.warning(self, "Drive disconnected",
                                "This drive is no longer available. Reconnect it and refresh.")
            return
        self._add_source_path(root)
        self._goto(1)

    # ------------------------------------------------------------ Organizer
    def _organizer_page(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        filters = QHBoxLayout()
        self.preview_search = QLineEdit()
        self.preview_search.setPlaceholderText("Search file name…")
        self.preview_search.textChanged.connect(self._refresh_preview)
        self.preview_category = QComboBox()
        self.preview_category.addItem("All categories")
        self.preview_category.currentTextChanged.connect(self._refresh_preview)
        self.preview_min_size = QSpinBox()
        self.preview_min_size.setRange(0, 10_000_000)
        self.preview_min_size.setSuffix(" KB min")
        self.preview_min_size.valueChanged.connect(self._refresh_preview)
        filters.addWidget(self.preview_search, 1)
        filters.addWidget(self.preview_category)
        filters.addWidget(self.preview_min_size)
        lay.addLayout(filters)

        self.preview_table = _table(["✓", "File Name", "Ext", "Category",
                                     "Original Location", "Destination Location",
                                     "Size", "Status"])
        lay.addWidget(self.preview_table, 1)

        row = QHBoxLayout()
        sel_all = _btn("Select All")
        sel_all.clicked.connect(lambda: self._select_preview(True))
        sel_none = _btn("Deselect All")
        sel_none.clicked.connect(lambda: self._select_preview(False))
        sel_cat = _btn("Select by Category")
        sel_cat.clicked.connect(self._select_by_category)
        dup_combo_label = QLabel("Duplicates:")
        self.dup_policy = QComboBox()
        self.dup_policy.addItems(["Keep both (rename)", "Skip duplicates"])
        row.addWidget(sel_all)
        row.addWidget(sel_none)
        row.addWidget(sel_cat)
        row.addWidget(dup_combo_label)
        row.addWidget(self.dup_policy)
        row.addStretch()
        lay.addLayout(row)

        self.org_progress = QProgressBar()
        self.org_progress.setVisible(False)
        lay.addWidget(self.org_progress)
        actions = QHBoxLayout()
        self.organize_btn = _btn("Organize Selected Files", gold=True)
        self.organize_btn.clicked.connect(self._organize)
        report_btn = _btn("Export Report…")
        report_btn.clicked.connect(self._export_report)
        actions.addWidget(self.organize_btn)
        actions.addWidget(report_btn)
        actions.addStretch()
        lay.addLayout(actions)
        return page

    def _current_plan(self):
        dest = self.dest_edit.text().strip()
        if not dest or not self.entries:
            return []
        return build_plan(self.entries, dest, self._structure())

    def _refresh_preview(self):
        if not hasattr(self, "preview_table"):
            return
        cats = sorted({e["category"] for e in self.entries})
        current = self.preview_category.currentText()
        self.preview_category.blockSignals(True)
        self.preview_category.clear()
        self.preview_category.addItem("All categories")
        self.preview_category.addItems(cats)
        self.preview_category.setCurrentText(current if current in cats else "All categories")
        self.preview_category.blockSignals(False)

        self.plan = self._current_plan()
        search = self.preview_search.text().lower()
        cat = self.preview_category.currentText()
        min_bytes = self.preview_min_size.value() * 1024
        visible = [p for p in self.plan
                   if (not search or search in p["name"].lower())
                   and (cat == "All categories" or p["category"] == cat)
                   and p["size"] >= min_bytes]
        self.visible_plan = visible
        self.preview_table.setRowCount(len(visible))
        for i, p in enumerate(visible):
            _set_row(self.preview_table, i,
                     ["", p["name"], p["ext"] or "(none)", p["category"], p["path"],
                      p["dest_path"], human_size(p["size"]), p.get("status", "Ready")],
                     checkable=True)
        if not self.entries:
            self._status("No scan results yet — scan a folder or drive first.")
        elif not self.dest_edit.text().strip():
            self._status("Choose a destination folder on the Scan Folder page to preview destinations.")

    def _select_preview(self, checked):
        for r in range(self.preview_table.rowCount()):
            item = self.preview_table.item(r, 0)
            if item:
                item.setCheckState(Qt.Checked if checked else Qt.Unchecked)

    def _select_by_category(self):
        cats = sorted({e["category"] for e in self.entries})
        if not cats:
            return
        cat, ok = QInputDialog.getItem(self, "Select by category", "Category:", cats, 0, False)
        if not ok:
            return
        for r, p in enumerate(getattr(self, "visible_plan", [])):
            item = self.preview_table.item(r, 0)
            if item:
                item.setCheckState(Qt.Checked if p["category"] == cat else Qt.Unchecked)

    def _selected_plan(self):
        selected = []
        for r, p in enumerate(getattr(self, "visible_plan", [])):
            item = self.preview_table.item(r, 0)
            if item and item.checkState() == Qt.Checked:
                selected.append(p)
        return selected

    def _organize(self):
        plan = self._selected_plan()
        dest = self.dest_edit.text().strip()
        if not plan:
            QMessageBox.information(self, "FileNest",
                                    "Nothing selected. Scan first, choose a destination, "
                                    "then tick the files to organize.")
            return
        mode, structure = self._mode(), self._structure()
        total_size = sum(p["size"] for p in plan)
        ok, needed, free = check_space(plan, dest, mode)
        if not ok:
            QMessageBox.warning(self, "Not enough space",
                                f"Needed: {human_size(needed)}\nFree: {human_size(free)}\n"
                                "Choose another destination or fewer files.")
            return
        text = (f"{mode.upper()} {len(plan):,} files ({human_size(total_size)})\n"
                f"Destination: {dest}\nStructure: {structure}-wise\n")
        if mode == "move":
            text += "\nMOVE will change the original locations of these files. " \
                    "Nothing will be overwritten; name conflicts get _001, _002… names. " \
                    "You can undo this operation from History & Reports."
        if QMessageBox.question(self, "Confirm organization", text) != QMessageBox.Yes:
            return
        self.organizer = Organizer(self.db)
        self.organize_btn.setEnabled(False)
        self.org_progress.setVisible(True)
        self.org_progress.setRange(0, len(plan))
        policy = "skip" if self.dup_policy.currentText().startswith("Skip") else "rename"
        verify = self.verify_check.isChecked()
        source_label = "; ".join(self.sources)
        self._run_worker(
            lambda cb: self.organizer.execute(
                plan, dest, mode=mode, structure=structure, verify=verify,
                duplicate_policy=policy, progress_cb=cb, source_label=source_label),
            self._organize_progress, self._organize_done)

    def _organize_progress(self, d):
        self.org_progress.setValue(d["index"])
        self._status(f"Organizing {d['index']:,}/{d['total']:,} — done {d['done']:,}, "
                     f"skipped {d['skipped']:,}, failed {d['failed']:,} — {d['current']}")

    def _organize_done(self, result):
        self.last_result = result
        self.organize_btn.setEnabled(True)
        self.org_progress.setVisible(False)
        if not result.get("ok"):
            QMessageBox.warning(self, "FileNest",
                                f"Operation could not start: {result.get('error', 'unknown')}")
            return
        msg = (f"Done: {result['done']:,}  Skipped: {result['skipped']:,}  "
               f"Failed: {result['failed']:,}"
               + ("  (cancelled)" if result.get("cancelled") else ""))
        self._status(msg)
        QMessageBox.information(self, "FileNest — Organization complete",
                                msg + "\n\nA branded report can be exported with Export Report. "
                                      "Undo is available in History & Reports.")
        self._refresh_preview()

    def _export_report(self):
        if not self.entries:
            QMessageBox.information(self, "FileNest", "Scan first, then export a report.")
            return
        fmt, ok = QInputDialog.getItem(self, "Export report", "Format:",
                                       ["html", "csv", "txt", "json", "pdf"], 0, False)
        if not ok:
            return
        summary = summarize(self.entries, self.plan, self.last_result,
                            source="; ".join(self.sources),
                            destination=self.dest_edit.text().strip())
        folder = os.path.join(app_data_dir(), "reports")
        if fmt == "pdf":
            path = self._report_pdf(summary, folder)
        else:
            path = write_report(summary, folder, fmt)
        self.db.add_report(f"FileNest report ({fmt})", path,
                           f"{summary['total_files']} files")
        QMessageBox.information(self, "Report saved",
                                f"Report saved:\n{path}\n\nFileNest — Developed by MEEM ONLINE ACADEMY")
        self._open_path(path)

    def _report_pdf(self, summary, folder):
        from PySide6.QtGui import QTextDocument
        from PySide6.QtPrintSupport import QPrinter
        from core.reports import to_html
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, f"FileNest-Report-{time.strftime('%Y%m%d-%H%M%S')}.pdf")
        doc = QTextDocument()
        doc.setHtml(to_html(summary))
        printer = QPrinter(QPrinter.HighResolution)
        printer.setOutputFormat(QPrinter.PdfFormat)
        printer.setOutputFileName(path)
        doc.print_(printer)
        return path

    def _open_path(self, path):
        try:
            if sys.platform.startswith("win"):
                os.startfile(path)  # noqa: S606
            elif sys.platform == "darwin":
                subprocess.Popen(["open", path])
            else:
                subprocess.Popen(["xdg-open", path])
        except Exception:
            pass

    def _open_location(self, path):
        try:
            if sys.platform.startswith("win"):
                subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
            else:
                self._open_path(os.path.dirname(path))
        except Exception:
            pass

    # --------------------------------------------------------------- Search
    def _search_page(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        row = QHBoxLayout()
        self.search_text = QLineEdit()
        self.search_text.setPlaceholderText("File name or part of name…")
        self.search_ext = QLineEdit()
        self.search_ext.setPlaceholderText("Extension e.g. .cdr")
        self.search_ext.setMaximumWidth(150)
        self.search_filter = QComboBox()
        self.search_filter.addItems(["All files", "Images only", "Design files only",
                                     "Documents only", "Large files (>100 MB)",
                                     "No extension", "Unknown extensions"])
        go = _btn("Search", gold=True)
        go.clicked.connect(self._run_search)
        row.addWidget(self.search_text, 1)
        row.addWidget(self.search_ext)
        row.addWidget(self.search_filter)
        row.addWidget(go)
        lay.addLayout(row)
        dates = QHBoxLayout()
        self.search_from = QDateEdit()
        self.search_from.setCalendarPopup(True)
        self.search_from.setDate(self.search_from.date().addYears(-30))
        self.search_to = QDateEdit()
        self.search_to.setCalendarPopup(True)
        self.search_to.setDate(self.search_to.date().addDays(1))
        dates.addWidget(QLabel("Modified from:"))
        dates.addWidget(self.search_from)
        dates.addWidget(QLabel("to:"))
        dates.addWidget(self.search_to)
        dates.addStretch()
        lay.addLayout(dates)
        self.search_table = _table(["File Name", "Ext", "Category", "Size",
                                    "Modified", "Full Path"])
        self.search_table.doubleClicked.connect(self._search_open)
        lay.addWidget(self.search_table, 1)
        open_btn = _btn("Open File Location in Explorer")
        open_btn.clicked.connect(self._search_open)
        lay.addWidget(open_btn)
        return page

    def _run_search(self):
        text = self.search_text.text().lower()
        ext = self.search_ext.text().strip().lower()
        if ext and not ext.startswith("."):
            ext = "." + ext
        mode = self.search_filter.currentText()
        t_from = self.search_from.dateTime().toSecsSinceEpoch()
        t_to = self.search_to.dateTime().toSecsSinceEpoch()
        design = {"CorelDRAW Files", "Photoshop Files", "EPS Files",
                  "Adobe Illustrator Files", "Vector Graphics", "InDesign Files"}
        results = []
        for e in self.entries:
            if text and text not in e["name"].lower():
                continue
            if ext and e["ext"] != ext:
                continue
            if not (t_from <= e["mtime"] <= t_to):
                continue
            if mode == "Images only" and e["category"] != "Image Files":
                continue
            if mode == "Design files only" and e["category"] not in design:
                continue
            if mode == "Documents only" and e["category"] not in ("Office Documents", "PDF Files"):
                continue
            if mode.startswith("Large") and e["size"] <= 100 * 1024 * 1024:
                continue
            if mode == "No extension" and e["ext"]:
                continue
            if mode == "Unknown extensions" and not e["category"].startswith("Other"):
                continue
            results.append(e)
        self.search_results = results
        self.search_table.setRowCount(len(results))
        for i, e in enumerate(results):
            _set_row(self.search_table, i,
                     [e["name"], e["ext"] or "(none)", e["category"], human_size(e["size"]),
                      time.strftime("%Y-%m-%d", time.localtime(e["mtime"])), e["path"]])
        self._status(f"Search: {len(results):,} file(s) found.")

    def _search_open(self):
        row = self.search_table.currentRow()
        if 0 <= row < len(getattr(self, "search_results", [])):
            self._open_location(self.search_results[row]["path"])

    # ------------------------------------------------------------ Duplicates
    def _duplicate_page(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.addWidget(QLabel("Exact duplicates are found by name, size and SHA-256 hash. "
                             "FileNest never deletes duplicates automatically."))
        row = QHBoxLayout()
        self.dup_btn = _btn("Find Duplicates", gold=True)
        self.dup_btn.clicked.connect(self._find_duplicates)
        self.dup_info = QLabel("Scan first, then run duplicate detection.")
        row.addWidget(self.dup_btn)
        row.addWidget(self.dup_info, 1)
        lay.addLayout(row)
        self.dup_table = _table(["Group", "Size", "Copies", "File Paths"])
        lay.addWidget(self.dup_table, 1)
        return page

    def _find_duplicates(self):
        if not self.entries:
            QMessageBox.information(self, "FileNest", "Scan a folder first.")
            return
        self.dup_btn.setEnabled(False)
        self._status("Hashing files for duplicate detection…")
        entries = list(self.entries)
        self._run_worker(lambda cb: find_duplicates(entries, progress_cb=cb),
                         lambda d: self._status(
                             f"Hashing {d['index']:,}/{d['total']:,} — {d['current']}"),
                         self._duplicates_done)

    def _duplicates_done(self, result):
        self.dup_btn.setEnabled(True)
        exact = result.get("exact", [])
        self.dup_table.setRowCount(len(exact))
        for i, g in enumerate(exact):
            _set_row(self.dup_table, i,
                     [i + 1, human_size(g["size"]), len(g["files"]),
                      "\n".join(g["files"])])
        self.dup_table.resizeRowsToContents()
        msg = (f"{len(exact)} exact duplicate group(s), "
               f"{human_size(result.get('wasted', 0))} reclaimable. "
               f"{len(result.get('same_name', []))} same-name/different-content group(s). "
               "Use Organizer duplicate option: Keep both (rename) or Skip duplicates.")
        self.dup_info.setText(msg)
        self._status(msg)

    # --------------------------------------------------------------- Storage
    def _storage_page(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.addWidget(QLabel("Storage by category"))
        self.storage_chart = BarChart()
        lay.addWidget(self.storage_chart)
        lay.addWidget(QLabel("Storage by extension"))
        self.storage_ext_chart = BarChart()
        lay.addWidget(self.storage_ext_chart)
        lay.addWidget(QLabel("Largest files"))
        self.largest_table = _table(["File", "Size", "Category", "Path"])
        lay.addWidget(self.largest_table, 1)
        return page

    def _refresh_storage(self):
        if not hasattr(self, "storage_chart"):
            return
        by_cat, by_ext = defaultdict(int), defaultdict(int)
        for e in self.entries:
            by_cat[e["category"]] += e["size"]
            by_ext[e["ext"] or "(none)"] += e["size"]
        self.storage_chart.set_data([(k, v, human_size(v)) for k, v in
                                     sorted(by_cat.items(), key=lambda kv: -kv[1])])
        self.storage_ext_chart.set_data([(k, v, human_size(v)) for k, v in
                                         sorted(by_ext.items(), key=lambda kv: -kv[1])])
        largest = sorted(self.entries, key=lambda e: -e["size"])[:30]
        self.largest_table.setRowCount(len(largest))
        for i, e in enumerate(largest):
            _set_row(self.largest_table, i,
                     [e["name"], human_size(e["size"]), e["category"], e["path"]])

    # -------------------------------------------------------- Custom ext.
    def _custom_page(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.addWidget(QLabel("Built-in categories are always active. Add your own "
                             "extensions and destination folders here — saved permanently."))
        self.custom_table = _table(["Extension", "Category", "Destination Folder", "Type"])
        lay.addWidget(self.custom_table, 1)
        form = QHBoxLayout()
        self.custom_ext = QLineEdit()
        self.custom_ext.setPlaceholderText(".xyz")
        self.custom_cat = QLineEdit()
        self.custom_cat.setPlaceholderText("Custom Design")
        self.custom_folder = QLineEdit()
        self.custom_folder.setPlaceholderText("Custom_Design")
        add = _btn("Add / Update", gold=True)
        add.clicked.connect(self._add_custom)
        delete = _btn("Delete Selected Custom")
        delete.clicked.connect(self._delete_custom)
        for w in (self.custom_ext, self.custom_cat, self.custom_folder, add, delete):
            form.addWidget(w)
        lay.addLayout(form)
        row = QHBoxLayout()
        export = _btn("Export Settings…")
        export.clicked.connect(self._export_custom)
        import_ = _btn("Import Settings…")
        import_.clicked.connect(self._import_custom)
        row.addWidget(export)
        row.addWidget(import_)
        row.addStretch()
        lay.addLayout(row)
        return page

    def _refresh_custom(self):
        if not hasattr(self, "custom_table"):
            return
        custom = self.db.custom_map()
        rows = []
        for category, folder, exts in DEFAULT_CATEGORIES:
            for e in exts:
                if e not in custom:
                    rows.append((e, category, folder, "Built-in"))
        for e, (category, folder) in sorted(custom.items()):
            rows.append((e, category, folder, "Custom"))
        self.custom_rows = rows
        self.custom_table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            _set_row(self.custom_table, i, list(r))

    def _add_custom(self):
        ext = self.custom_ext.text().strip().lower()
        cat = self.custom_cat.text().strip()
        folder = self.custom_folder.text().strip()
        if not ext or not cat or not folder:
            QMessageBox.information(self, "FileNest",
                                    "Enter extension, category and destination folder.")
            return
        self.db.set_custom(ext, cat, folder)
        self._refresh_custom()
        self._status(f"Custom extension {ext} saved. Rescan to apply it.")

    def _delete_custom(self):
        row = self.custom_table.currentRow()
        if 0 <= row < len(getattr(self, "custom_rows", [])):
            ext, _c, _f, kind = self.custom_rows[row]
            if kind != "Custom":
                QMessageBox.information(self, "FileNest",
                                        "Built-in mappings cannot be deleted; "
                                        "override them by adding the same extension as custom.")
                return
            self.db.delete_custom(ext)
            self._refresh_custom()

    def _export_custom(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export extension settings",
                                              "filenest-extensions.json", "JSON (*.json)")
        if path:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self.db.custom_map(), f, ensure_ascii=False, indent=2)
            self._status(f"Extension settings exported to {path}")

    def _import_custom(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import extension settings",
                                              "", "JSON (*.json)")
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            for ext, pair in data.items():
                self.db.set_custom(ext, pair[0], pair[1])
            self._refresh_custom()
            self._status(f"Imported {len(data)} custom extension(s). Rescan to apply.")
        except Exception as exc:
            QMessageBox.warning(self, "Import failed", str(exc))

    # --------------------------------------------------------------- History
    def _history_page(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.addWidget(QLabel("Operation history (transaction log) — undo is available "
                             "for completed operations."))
        self.history_table = _table(["ID", "Date", "Mode", "Status", "Destination", "Summary"])
        lay.addWidget(self.history_table, 1)
        row = QHBoxLayout()
        undo = _btn("Undo Selected Operation", gold=True)
        undo.clicked.connect(self._undo_selected)
        refresh = _btn("Refresh")
        refresh.clicked.connect(self._refresh_history)
        row.addWidget(undo)
        row.addWidget(refresh)
        row.addStretch()
        lay.addLayout(row)
        lay.addWidget(QLabel("Saved reports:"))
        self.reports_table = _table(["Date", "Title", "Path"])
        self.reports_table.doubleClicked.connect(self._open_report)
        lay.addWidget(self.reports_table)
        return page

    def _refresh_history(self):
        if not hasattr(self, "history_table"):
            return
        ops = self.db.operations()
        self.history_ops = ops
        self.history_table.setRowCount(len(ops))
        for i, op in enumerate(ops):
            _set_row(self.history_table, i,
                     [op["id"], time.strftime("%Y-%m-%d %H:%M", time.localtime(op["started"])),
                      op["mode"], op["status"], op["destination"], op["summary"] or ""])
        reports = self.db.reports()
        self.history_reports = reports
        self.reports_table.setRowCount(len(reports))
        for i, r in enumerate(reports):
            _set_row(self.reports_table, i,
                     [time.strftime("%Y-%m-%d %H:%M", time.localtime(r["created"])),
                      r["title"], r["path"]])

    def _open_report(self):
        row = self.reports_table.currentRow()
        if 0 <= row < len(getattr(self, "history_reports", [])):
            self._open_path(self.history_reports[row]["path"])

    def _undo_selected(self):
        row = self.history_table.currentRow()
        if not (0 <= row < len(getattr(self, "history_ops", []))):
            QMessageBox.information(self, "FileNest", "Select an operation first.")
            return
        op = self.history_ops[row]
        if op["status"] not in ("completed", "cancelled"):
            QMessageBox.information(self, "FileNest",
                                    "Only completed or cancelled operations can be undone.")
            return
        text = ("Undo this MOVE? Files will be moved back to their original locations."
                if op["mode"] == "move" else
                "Remove only the copies created by this COPY operation? "
                "Original and pre-existing files are never touched.")
        if QMessageBox.question(self, "Confirm undo", text) != QMessageBox.Yes:
            return
        result = undo_operation(self.db, op["id"])
        QMessageBox.information(self, "Undo complete",
                                f"Restored: {result.get('restored', 0)}  "
                                f"Copies removed: {result.get('removed', 0)}  "
                                f"Failed: {result.get('failed', 0)}")
        self._refresh_history()

    def _check_recovery(self):
        unfinished = self.db.unfinished_operations()
        if unfinished:
            self._status(f"Recovery: {len(unfinished)} interrupted operation(s) found in "
                         "History & Reports. Completed files are logged; you can undo them there.")

    # -------------------------------------------------------------- Settings
    def _settings_page(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.addWidget(QLabel("FileNest Settings — by MEEM ONLINE ACADEMY"))
        form = QGroupBox("Defaults")
        fl = QVBoxLayout(form)
        self.set_structure = QComboBox()
        self.set_structure.addItems(["category", "extension"])
        self.set_mode = QComboBox()
        self.set_mode.addItems(["copy", "move"])
        self.set_theme = QComboBox()
        self.set_theme.addItems(["light", "dark"])
        self.set_dup = QComboBox()
        self.set_dup.addItems(["Keep both (rename)", "Skip duplicates"])
        self.set_verify = QCheckBox("Verify copies with SHA-256")
        self.set_confirm = QCheckBox("Ask for confirmation before organizing")
        self.set_confirm.setChecked(True)
        for label, widget in (("Default organization structure:", self.set_structure),
                              ("Default mode:", self.set_mode),
                              ("Theme:", self.set_theme),
                              ("Duplicate handling:", self.set_dup)):
            row = QHBoxLayout()
            row.addWidget(QLabel(label))
            row.addWidget(widget, 1)
            fl.addLayout(row)
        fl.addWidget(self.set_verify)
        fl.addWidget(self.set_confirm)
        lay.addWidget(form)
        save = _btn("Save Settings", gold=True)
        save.clicked.connect(self._save_settings)
        lay.addWidget(save)
        lay.addWidget(QLabel("Settings, custom extensions, history and reports are stored "
                             "locally in your user profile. FileNest works fully offline."))
        lay.addStretch()
        return page

    def _apply_settings(self):
        s = self.db.all_settings()
        if s.get("structure") == "extension":
            self.structure_extension.setChecked(True)
            self.set_structure.setCurrentText("extension")
        if s.get("mode") == "move":
            self.mode_move.setChecked(True)
            self.set_mode.setCurrentText("move")
        if s.get("destination"):
            self.dest_edit.setText(s["destination"])
        self.verify_check.setChecked(bool(s.get("verify", True)))
        self.set_verify.setChecked(bool(s.get("verify", True)))
        if s.get("duplicates"):
            self.dup_policy.setCurrentText(s["duplicates"])
            self.set_dup.setCurrentText(s["duplicates"])
        theme = s.get("theme", "light")
        self.set_theme.setCurrentText(theme)
        self.setStyleSheet(DARK_QSS if theme == "dark" else LIGHT_QSS)

    def _save_settings(self):
        self.db.set_setting("structure", self.set_structure.currentText())
        self.db.set_setting("mode", self.set_mode.currentText())
        self.db.set_setting("theme", self.set_theme.currentText())
        self.db.set_setting("duplicates", self.set_dup.currentText())
        self.db.set_setting("verify", self.set_verify.isChecked())
        self.db.set_setting("confirm", self.set_confirm.isChecked())
        self.db.set_setting("destination", self.dest_edit.text().strip())
        self._apply_settings()
        self._status("Settings saved.")

    # ----------------------------------------------------------------- About
    def _about_page(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        title = QLabel("FileNest")
        title.setStyleSheet("font-size:30px; font-weight:bold; color:#092B4D;")
        lay.addWidget(title)
        body = QLabel(
            "Smart File Organizer & Drive Manager\n"
            "Organize Everything. Find Anything.\n\n"
            "Product: FileNest\n"
            "Category: Smart File Organizer & Drive Manager\n"
            f"Version: {APP_VERSION}\n"
            "Developed & Published By: MEEM ONLINE ACADEMY\n"
            "Learn • Create • Innovate\n\n"
            "FileNest scans folders and drives, classifies files by extension "
            "(design files, images, documents, media, archives and more), shows a "
            "full preview, and organizes them safely with COPY or MOVE — never "
            "overwriting, never auto-deleting, with duplicate detection, undo, "
            "search, storage analysis and branded reports. Works fully offline.\n\n"
            "Technology for Smarter Workflows.\n\n"
            "© 2026 MEEM ONLINE ACADEMY. All Rights Reserved.\n"
            "Third-party components: Python, PySide6 (Qt), SQLite — see LICENSES.")
        body.setWordWrap(True)
        lay.addWidget(body)
        lay.addStretch()
        footer = QLabel("A Product by MEEM ONLINE ACADEMY")
        footer.setStyleSheet("font-weight:bold; color:#174875;")
        lay.addWidget(footer)
        return page
