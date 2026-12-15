"""FileNest Easy Way home screen — aasaan tareeqa, wazeh wazeh.

Step 1: folder chunein. Step 2: file type chunein (maslan CDR) —
software saari woh files dhoond kar dikha deta hai. Step 3: mili hui
files par tick lagayen. Step 4: destination folder chunein aur
MOVE ya COPY dabayen. Bas.
Advanced pages (Scan, Organizer, Duplicates, Storage...) sidebar mein
alag maujood hain.
"""
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QMessageBox, QProgressBar, QPushButton, QScrollArea,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from core.classifier import EASY_TYPES, filter_entries_by_type
from core.drives import human_size, list_drives
from core.organizer import Organizer, build_flat_plan, check_space, undo_operation
from core.safety import is_protected
from core.scanner import Scanner


def _big(text, gold=False):
    b = QPushButton(text)
    b.setProperty("class", "bigGold" if gold else "big")
    b.setMinimumHeight(50)
    return b


def _step_card(number, title, desc):
    frame = QFrame()
    frame.setProperty("class", "stepCard")
    lay = QVBoxLayout(frame)
    lay.setContentsMargins(16, 12, 16, 14)
    head = QLabel(f"Step {number} — {title}")
    head.setProperty("class", "stepTitle")
    lay.addWidget(head)
    if desc:
        d = QLabel(desc)
        d.setProperty("class", "stepDesc")
        d.setWordWrap(True)
        lay.addWidget(d)
    return frame, lay


class EasyPageMixin:
    """Easy Way page; mixed into MainWindow (uses self.db, self._run_worker,
    self._status, self._open_path)."""

    # ------------------------------------------------------------------ UI
    def _easy_page(self):
        self.easy_source = ""
        self.easy_type = None
        self.easy_entries = []       # type-filtered results
        self.easy_visible = []       # rows currently shown (after name filter)
        self.easy_dest = ""
        self.easy_last_op = None
        self.easy_busy = False

        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setSpacing(14)

        intro = QLabel("Aasaan Tareeqa — آسان طریقہ\n"
                       "Ek waqt mein sirf ek type search hoti hai. Drive ya "
                       "folder chunein, type dabayen (maslan CDR) — poori "
                       "hard disk se saari CDR files mil jayengi, phir unhein "
                       "ek folder mein MOVE kar dein taake woh jagah khaali "
                       "ho jaye aur sab ek jagah munazzam ho jaye.")
        intro.setWordWrap(True)
        intro.setStyleSheet("font-size:14px;")
        lay.addWidget(intro)

        # ---- Step 1: poori drive ya ek folder
        card, cl = _step_card(1, "Drive ya Folder Chunein — ڈرائیو یا فولڈر چنیں",
                              "Poori hard disk search karni hai to drive chunein "
                              "(maslan D drive). Sirf ek folder dekhna hai to "
                              "folder chunein.")
        drive_row = QHBoxLayout()
        self.easy_drive_combo = QComboBox()
        self.easy_drive_combo.setMinimumHeight(50)
        self.easy_drive_combo.setStyleSheet("font-size:15px; font-weight:bold;")
        self._easy_refresh_drives()
        self.easy_drive_btn = _big("Poori Drive Search Karein", gold=True)
        self.easy_drive_btn.clicked.connect(self._easy_pick_drive)
        drive_row.addWidget(self.easy_drive_combo, 1)
        drive_row.addWidget(self.easy_drive_btn)
        cl.addLayout(drive_row)
        row = QHBoxLayout()
        self.easy_src_btn = _big("Ya Sirf Ek Folder Chunein")
        self.easy_src_btn.clicked.connect(self._easy_pick_source)
        self.easy_src_label = QLabel("Abhi kuch nahi chuna — pehle drive ya "
                                     "folder chunein.")
        self.easy_src_label.setProperty("class", "pathLabel")
        self.easy_src_label.setWordWrap(True)
        row.addWidget(self.easy_src_btn)
        row.addWidget(self.easy_src_label, 1)
        cl.addLayout(row)
        self.easy_subfolders = QCheckBox(
            "Andar ke sub-folders mein bhi dhoondein (recommended)")
        self.easy_subfolders.setChecked(True)
        self.easy_subfolders.toggled.connect(self._easy_maybe_search)
        cl.addWidget(self.easy_subfolders)
        lay.addWidget(card)

        # ---- Step 2: file type
        card, cl = _step_card(2, "File Type Chunein — قسم چنیں",
                              "Ek type dabayen, maslan CDR — software saari "
                              "CDR files dhoond kar neeche dikha dega.")
        grid = QGridLayout()
        grid.setSpacing(9)
        self.easy_type_buttons = {}
        for i, (key, en, ur, _exts) in enumerate(EASY_TYPES):
            b = QPushButton(f"{en}\n{ur}")
            b.setProperty("class", "typeBtn")
            b.setCheckable(True)
            b.setMinimumHeight(56)
            b.clicked.connect(lambda _c=False, k=key: self._easy_pick_type(k))
            grid.addWidget(b, i // 4, i % 4)
            self.easy_type_buttons[key] = b
        cl.addLayout(grid)
        self.easy_progress = QProgressBar()
        self.easy_progress.setRange(0, 0)
        self.easy_progress.setVisible(False)
        cl.addWidget(self.easy_progress)
        self.easy_cancel_btn = QPushButton("Search Rok Dein (Cancel)")
        self.easy_cancel_btn.setVisible(False)
        self.easy_cancel_btn.clicked.connect(
            lambda: self.scanner and self.scanner.cancel())
        cl.addWidget(self.easy_cancel_btn)
        self.easy_search_info = QLabel("")
        self.easy_search_info.setWordWrap(True)
        cl.addWidget(self.easy_search_info)
        lay.addWidget(card)

        # ---- Step 3: found files
        card, cl = _step_card(3, "Mili Hui Files — ملی ہوئی فائلیں",
                              "Jo files Move/Copy karni hain un par tick "
                              "laga rehne dein, baqi ka tick hata dein.")
        self.easy_count = QLabel("Abhi koi file nahi mili.")
        self.easy_count.setProperty("class", "countLabel")
        cl.addWidget(self.easy_count)
        tools = QHBoxLayout()
        sel_all = QPushButton("Sab Select Karein")
        sel_all.clicked.connect(lambda: self._easy_select(True))
        sel_none = QPushButton("Sab Hata Dein")
        sel_none.clicked.connect(lambda: self._easy_select(False))
        self.easy_filter = QLineEdit()
        self.easy_filter.setPlaceholderText("Naam se dhoondein… (search in list)")
        self.easy_filter.textChanged.connect(self._easy_fill_table)
        tools.addWidget(sel_all)
        tools.addWidget(sel_none)
        tools.addWidget(self.easy_filter, 1)
        cl.addLayout(tools)
        self.easy_table = QTableWidget(0, 4)
        self.easy_table.setHorizontalHeaderLabels(
            ["✓", "File ka Naam", "Size", "Kahan Pari Hai (location)"])
        self.easy_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.Interactive)
        self.easy_table.horizontalHeader().setStretchLastSection(True)
        self.easy_table.setColumnWidth(0, 42)
        self.easy_table.setColumnWidth(1, 300)
        self.easy_table.setColumnWidth(2, 110)
        self.easy_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.easy_table.setAlternatingRowColors(True)
        self.easy_table.setMinimumHeight(230)
        self.easy_table.itemChanged.connect(lambda _i: self._easy_update_count())
        cl.addWidget(self.easy_table)
        lay.addWidget(card)

        # ---- Step 4: destination + move/copy
        card, cl = _step_card(4, "Kahan Rakhni Hain? — کہاں رکھنی ہیں؟",
                              "Woh folder chunein jahan ye files rakhni hain, "
                              "phir Move ya Copy dabayen.")
        row = QHBoxLayout()
        self.easy_dest_btn = _big("Destination Folder Chunein")
        self.easy_dest_btn.clicked.connect(self._easy_pick_dest)
        self.easy_dest_label = QLabel("Abhi destination folder nahi chuna.")
        self.easy_dest_label.setProperty("class", "pathLabel")
        self.easy_dest_label.setWordWrap(True)
        row.addWidget(self.easy_dest_btn)
        row.addWidget(self.easy_dest_label, 1)
        cl.addLayout(row)
        self.easy_subfolder = QCheckBox(
            "Destination ke andar type ke naam ka alag folder bana dein "
            "(maslan CDR naam ka folder)")
        cl.addWidget(self.easy_subfolder)
        actions = QHBoxLayout()
        self.easy_move_btn = _big("MOVE Karein (Default) — منتقل کریں", gold=True)
        self.easy_move_btn.clicked.connect(lambda: self._easy_transfer("move"))
        self.easy_copy_btn = _big("COPY Karein — نقل بنائیں")
        self.easy_copy_btn.clicked.connect(lambda: self._easy_transfer("copy"))
        actions.addWidget(self.easy_move_btn, 1)
        actions.addWidget(self.easy_copy_btn, 1)
        cl.addLayout(actions)
        note = QLabel("Default MOVE hai: files destination folder mein chali "
                      "jayengi aur purani jagah khaali ho jayegi — sab ek "
                      "jagah munazzam.   COPY sirf tab dabayen jab purani "
                      "jagah bhi files rakhni hon.   Koi file overwrite nahi "
                      "hogi — ek jaisay naam par _001, _002 lag jayega.")
        note.setWordWrap(True)
        note.setProperty("class", "stepDesc")
        cl.addWidget(note)
        self.easy_work_progress = QProgressBar()
        self.easy_work_progress.setVisible(False)
        cl.addWidget(self.easy_work_progress)
        done_row = QHBoxLayout()
        self.easy_open_btn = QPushButton("Destination Folder Kholen")
        self.easy_open_btn.clicked.connect(
            lambda: self.easy_dest and self._open_path(self.easy_dest))
        self.easy_open_btn.setEnabled(False)
        self.easy_undo_btn = QPushButton("Wapas Le Aayen (Undo)")
        self.easy_undo_btn.clicked.connect(self._easy_undo)
        self.easy_undo_btn.setEnabled(False)
        done_row.addWidget(self.easy_open_btn)
        done_row.addWidget(self.easy_undo_btn)
        done_row.addStretch()
        cl.addLayout(done_row)
        lay.addWidget(card)

        hint = QLabel("Zyada options chahiyein (poori drive scan, duplicates, "
                      "reports) to left side wale pages kholein — woh advanced "
                      "cheezein alag pages par hain.")
        hint.setWordWrap(True)
        hint.setProperty("class", "stepDesc")
        lay.addWidget(hint)
        lay.addStretch()

        scroll.setWidget(inner)
        outer.addWidget(scroll)
        return page

    # ------------------------------------------------------------- actions
    def _easy_refresh_drives(self):
        self.easy_drives = list_drives()
        self.easy_drive_combo.clear()
        for d in self.easy_drives:
            self.easy_drive_combo.addItem(
                f"{d['root']}  {d['name']}  ({human_size(d['total'])}, "
                f"khaali {human_size(d['free'])})")

    def _easy_pick_drive(self):
        idx = self.easy_drive_combo.currentIndex()
        if not (0 <= idx < len(getattr(self, "easy_drives", []))):
            QMessageBox.information(self, "FileNest", "Pehle drive chunein.")
            return
        root = self.easy_drives[idx]["root"]
        if not os.path.exists(root):
            QMessageBox.warning(self, "FileNest",
                                "Ye drive ab maujood nahi. USB/external drive "
                                "laga kar dobara koshish karein.")
            self._easy_refresh_drives()
            return
        self.easy_source = root
        self.easy_subfolders.setChecked(True)
        self.easy_subfolders.setEnabled(False)
        self.easy_src_label.setText(
            f"Poori drive search hogi: {root} "
            "(Windows/system folders khud chhod diye jayenge)")
        self._status(f"Drive chun li: {root}")
        if self.easy_type:
            self._easy_search()
        else:
            self.easy_search_info.setText(
                "Bohat khoob! Ab Step 2 mein ek type dabayen, maslan CDR — "
                "poori drive se saari CDR files mil jayengi.")
            self._status("Ab Step 2 mein ek file type chunein, maslan CDR.")

    def _easy_pick_source(self):
        folder = QFileDialog.getExistingDirectory(
            self, "Step 1 — Folder chunein jahan mix files hain")
        if not folder:
            return
        if is_protected(folder):
            QMessageBox.warning(
                self, "FileNest",
                "Ye Windows ka system folder hai, isay nahi chuna ja sakta.\n"
                "Apna kaam wala folder chunein, maslan D drive ka folder.")
            return
        self.easy_source = folder
        self.easy_subfolders.setEnabled(True)
        self.easy_src_label.setText(folder)
        self._status(f"Folder chun liya: {folder}")
        if self.easy_type:
            self._easy_search()
        else:
            self.easy_search_info.setText(
                "Bohat khoob! Ab Step 2 mein file ki type dabayen, maslan CDR.")
            self._status("Ab Step 2 mein file type chunein, maslan CDR.")

    def _easy_pick_type(self, key):
        self.easy_type = key
        for k, b in self.easy_type_buttons.items():
            b.setChecked(k == key)
        if not self.easy_source:
            QMessageBox.information(
                self, "FileNest — Step 1 pehle",
                "Pehle Step 1 mein folder chunein, phir type dabayen.\n"
                "Folder chunte hi saari is type ki files mil jayengi.")
            self._status("Pehle Step 1 mein folder chunein.")
            return
        self._easy_search()

    def _easy_maybe_search(self, _checked=False):
        if self.easy_source and self.easy_type and not self.easy_busy:
            self._easy_search()

    def _easy_type_label(self):
        for key, en, _ur, _exts in EASY_TYPES:
            if key == self.easy_type:
                return en
        return self.easy_type or ""

    def _easy_search(self):
        if self.easy_busy or not self.easy_source or not self.easy_type:
            return
        self.easy_busy = True
        self.easy_progress.setVisible(True)
        self.easy_cancel_btn.setVisible(True)
        label = self._easy_type_label()
        self.easy_search_info.setText(f"{label} files dhoond raha hai…")
        self._status(f"{label} files dhoond raha hai…")
        exclude = []
        if self.easy_dest and os.path.abspath(self.easy_dest).startswith(
                os.path.abspath(self.easy_source)):
            exclude = [self.easy_dest]
        self.scanner = Scanner([self.easy_source], exclude_dirs=exclude,
                               custom=self.db.custom_map(),
                               recursive=self.easy_subfolders.isChecked())
        self._run_worker(lambda cb: self.scanner.run(cb),
                         self._easy_search_progress, self._easy_search_done)

    def _easy_search_progress(self, d):
        self.easy_search_info.setText(
            f"Dhoond raha hai… ab tak {d['files']:,} files dekhi, "
            f"{d['folders']:,} folders.")

    def _easy_search_done(self, result):
        self.easy_busy = False
        self.easy_progress.setVisible(False)
        self.easy_cancel_btn.setVisible(False)
        entries = result.get("entries", [])
        # Advanced pages bhi inhi results ko istemal kar sakte hain.
        self.entries = entries
        self.sources = [self.easy_source]
        self.easy_entries = filter_entries_by_type(entries, self.easy_type)
        label = self._easy_type_label()
        if self.easy_entries:
            msg = (f"{len(self.easy_entries):,} {label} files mil gayin "
                   f"(kul {len(entries):,} files mein se). "
                   "Neeche Step 3 mein dekhein.")
        else:
            msg = (f"Is folder mein koi {label} file nahi mili. "
                   "Doosri type dabayen ya doosra folder chunein.")
        self.easy_search_info.setText(msg)
        self._status(msg)
        self._easy_fill_table()

    def _easy_fill_table(self):
        text = self.easy_filter.text().strip().lower()
        self.easy_visible = [e for e in self.easy_entries
                             if not text or text in e["name"].lower()]
        self.easy_table.blockSignals(True)
        self.easy_table.setRowCount(len(self.easy_visible))
        for i, e in enumerate(self.easy_visible):
            tick = QTableWidgetItem("")
            tick.setCheckState(Qt.Checked)
            self.easy_table.setItem(i, 0, tick)
            self.easy_table.setItem(i, 1, QTableWidgetItem(e["name"]))
            self.easy_table.setItem(i, 2, QTableWidgetItem(human_size(e["size"])))
            self.easy_table.setItem(i, 3, QTableWidgetItem(e["path"]))
        self.easy_table.blockSignals(False)
        self._easy_update_count()

    def _easy_selected(self):
        picked = []
        for r, e in enumerate(self.easy_visible):
            item = self.easy_table.item(r, 0)
            if item and item.checkState() == Qt.Checked:
                picked.append(e)
        return picked

    def _easy_select(self, checked):
        self.easy_table.blockSignals(True)
        for r in range(self.easy_table.rowCount()):
            item = self.easy_table.item(r, 0)
            if item:
                item.setCheckState(Qt.Checked if checked else Qt.Unchecked)
        self.easy_table.blockSignals(False)
        self._easy_update_count()

    def _easy_update_count(self):
        if not hasattr(self, "easy_count"):
            return
        picked = self._easy_selected()
        total = sum(e["size"] for e in picked)
        label = self._easy_type_label()
        if not self.easy_entries:
            self.easy_count.setText("Abhi koi file nahi mili.")
        else:
            self.easy_count.setText(
                f"{len(self.easy_entries):,} {label} files mili — "
                f"in mein se {len(picked):,} select hain "
                f"(kul size {human_size(total)}).")

    def _easy_pick_dest(self):
        folder = QFileDialog.getExistingDirectory(
            self, "Step 4 — Destination folder chunein")
        if not folder:
            return
        if is_protected(folder):
            QMessageBox.warning(
                self, "FileNest",
                "Ye Windows ka system folder hai, yahan files nahi rakhi "
                "ja sakti. Koi aur folder chunein.")
            return
        self.easy_dest = folder
        self.easy_dest_label.setText(folder)
        self.easy_open_btn.setEnabled(True)
        self._status(f"Destination chun liya: {folder} — ab MOVE ya COPY dabayen.")

    def _easy_transfer(self, mode):
        if self.easy_busy:
            return
        picked = self._easy_selected()
        if not picked:
            QMessageBox.information(
                self, "FileNest",
                "Koi file select nahi hai.\n"
                "Pehle Step 1-2 se files dhoondein aur Step 3 mein tick lagayen.")
            return
        if not self.easy_dest:
            QMessageBox.information(
                self, "FileNest — Step 4",
                "Pehle Step 4 mein destination folder chunein, "
                "phir MOVE ya COPY dabayen.")
            return
        if os.path.normcase(os.path.abspath(self.easy_dest)) == \
                os.path.normcase(os.path.abspath(self.easy_source)):
            QMessageBox.warning(
                self, "FileNest",
                "Destination wahi folder hai jahan se files dhoondi hain.\n"
                "Koi doosra folder chunein taake files alag jagah jayen.")
            return
        # Jo files pehle se destination folder mein hain woh wahin rahengi
        dest_norm = os.path.normcase(os.path.abspath(self.easy_dest))
        already = [e for e in picked
                   if os.path.normcase(os.path.abspath(os.path.dirname(e["path"])))
                   == dest_norm]
        if already and not self.easy_subfolder.isChecked():
            picked = [e for e in picked if e not in already]
            if not picked:
                QMessageBox.information(
                    self, "FileNest",
                    "Select ki hui saari files pehle se isi destination "
                    "folder mein hain — kuch karne ki zaroorat nahi.")
                return
        subfolder = None
        if self.easy_subfolder.isChecked() and self.easy_type not in (None, "ALL"):
            subfolder = ("Other" if self.easy_type == "Other_Unknown"
                         else self.easy_type)
        plan = build_flat_plan(picked, self.easy_dest, subfolder=subfolder)
        total = sum(p["size"] for p in plan)
        ok, needed, free = check_space(plan, self.easy_dest, mode)
        if not ok:
            QMessageBox.warning(
                self, "FileNest — Jagah kam hai",
                f"Files ka size: {human_size(needed)}\n"
                f"Destination mein khali jagah: {human_size(free)}\n"
                "Koi aur folder/drive chunein ya kam files select karein.")
            return
        where = os.path.join(self.easy_dest, subfolder) if subfolder else self.easy_dest
        verb = "MOVE" if mode == "move" else "COPY"
        text = (f"{len(plan):,} files ({human_size(total)}) {verb} karni hain?\n\n"
                f"Kahan se: {self.easy_source}\n"
                f"Kahan: {where}\n\n")
        text += ("MOVE ke baad ye files purani jagah se hat jayengi. "
                 "Galti ho jaye to Undo se wapas aa sakti hain."
                 if mode == "move" else
                 "COPY ke baad purani files waisi hi rahengi, "
                 "destination mein nayi copy banegi.")
        text += "\nKoi file overwrite nahi hogi."
        if QMessageBox.question(self, f"FileNest — {verb} ki tasdeeq",
                                text) != QMessageBox.Yes:
            return
        self.easy_busy = True
        self.easy_move_btn.setEnabled(False)
        self.easy_copy_btn.setEnabled(False)
        self.easy_work_progress.setVisible(True)
        self.easy_work_progress.setRange(0, len(plan))
        self.organizer = Organizer(self.db)
        source_label = self.easy_source
        dest = self.easy_dest
        self._run_worker(
            lambda cb: self.organizer.execute(
                plan, dest, mode=mode, structure="flat", verify=True,
                duplicate_policy="rename", progress_cb=cb,
                source_label=source_label),
            self._easy_transfer_progress,
            lambda result: self._easy_transfer_done(result, mode, plan))

    def _easy_transfer_progress(self, d):
        self.easy_work_progress.setValue(d["index"])
        self._status(f"Kaam ho raha hai… {d['index']:,}/{d['total']:,} files.")

    def _easy_transfer_done(self, result, mode, plan):
        self.easy_busy = False
        self.easy_move_btn.setEnabled(True)
        self.easy_copy_btn.setEnabled(True)
        self.easy_work_progress.setVisible(False)
        if not result.get("ok"):
            QMessageBox.warning(
                self, "FileNest",
                "Kaam shuru nahi ho saka. Destination folder check karein.")
            return
        self.easy_last_op = result.get("operation_id")
        self.easy_undo_btn.setEnabled(bool(self.easy_last_op))
        verb = "Move" if mode == "move" else "Copy"
        msg = (f"Ho gaya! {result['done']:,} files {verb} ho gayin."
               + (f" {result['skipped']:,} chhod di gayin (pehle se wahan thin)."
                  if result.get("skipped") else "")
               + (f" {result['failed']:,} nahi ho sakin." if result.get("failed") else ""))
        self._status(msg)
        QMessageBox.information(self, "FileNest — Kaam mukammal", msg)
        if mode == "move":
            moved = {os.path.normcase(p["path"]) for p in plan
                     if p.get("status") == "Done"}
            self.easy_entries = [e for e in self.easy_entries
                                 if os.path.normcase(e["path"]) not in moved]
            self.entries = [e for e in self.entries
                            if os.path.normcase(e["path"]) not in moved]
            self._easy_fill_table()

    def _easy_undo(self):
        if not self.easy_last_op:
            return
        if QMessageBox.question(
                self, "FileNest — Undo",
                "Aakhri kaam wapas kar dein?\n"
                "Move hui files purani jagah wapas chali jayengi, "
                "copy hui files ki copy hat jayegi.") != QMessageBox.Yes:
            return
        result = undo_operation(self.db, self.easy_last_op)
        self.easy_undo_btn.setEnabled(False)
        self.easy_last_op = None
        msg = (f"Undo ho gaya: {result.get('restored', 0):,} files wapas, "
               f"{result.get('removed', 0):,} copies hat gayin"
               + (f", {result.get('failed', 0):,} nahi ho sakin."
                  if result.get("failed") else "."))
        self._status(msg)
        QMessageBox.information(self, "FileNest — Undo", msg)
        if self.easy_source and self.easy_type:
            self._easy_search()
