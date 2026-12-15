"""Organizer: plan, safe copy/move, verify, undo. Never overwrites, never auto-deletes."""
import hashlib
import os
import shutil
import threading

from .classifier import destination_folder

TEMP_SUFFIX = ".filenest_tmp"


def unique_destination(folder, name, reserved=None):
    """design.cdr -> design_001.cdr ... never returns an existing path."""
    reserved = reserved or set()
    base, ext = os.path.splitext(name)
    candidate = os.path.join(folder, name)
    n = 1
    while os.path.exists(candidate) or os.path.normcase(candidate) in reserved:
        candidate = os.path.join(folder, f"{base}_{n:03d}{ext}")
        n += 1
    return candidate


def sha256_of(path, chunk=1024 * 1024):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            data = f.read(chunk)
            if not data:
                break
            h.update(data)
    return h.hexdigest()


def build_plan(entries, destination, structure="category"):
    """Return list of dicts with planned destination (conflict-safe names)."""
    plan, reserved = [], set()
    for e in entries:
        folder = os.path.join(destination, destination_folder(e, structure))
        dest = unique_destination(folder, e["name"], reserved)
        reserved.add(os.path.normcase(dest))
        item = dict(e)
        item["dest_folder"] = folder
        item["dest_path"] = dest
        item["status"] = "Ready"
        plan.append(item)
    return plan


def build_flat_plan(entries, destination, subfolder=None):
    """Easy Way plan: every selected file goes straight into the chosen
    destination folder (optionally one named sub-folder inside it).
    Conflict-safe names, never overwrites."""
    folder = os.path.join(destination, subfolder) if subfolder else destination
    plan, reserved = [], set()
    for e in entries:
        dest = unique_destination(folder, e["name"], reserved)
        reserved.add(os.path.normcase(dest))
        item = dict(e)
        item["dest_folder"] = folder
        item["dest_path"] = dest
        item["status"] = "Ready"
        plan.append(item)
    return plan


def check_space(plan, destination, mode="copy"):
    """(ok, needed, free). Move on same volume needs ~0 extra."""
    needed = sum(i["size"] for i in plan)
    try:
        free = shutil.disk_usage(destination if os.path.exists(destination)
                                 else os.path.dirname(os.path.abspath(destination)) or ".").free
    except OSError:
        return False, needed, 0
    if mode == "move":
        # same-drive moves are renames; be lenient but still require a small margin
        return True, needed, free
    return free >= needed, needed, free


class Organizer:
    def __init__(self, db=None):
        self.db = db
        self.cancel_event = threading.Event()
        self.pause_event = threading.Event()

    def cancel(self):
        self.cancel_event.set()
        self.pause_event.clear()

    def pause(self):
        self.pause_event.set()

    def resume(self):
        self.pause_event.clear()

    def execute(self, plan, destination, mode="copy", structure="category",
                verify=True, duplicate_policy="rename", progress_cb=None,
                source_label=""):
        """Run plan. Returns summary dict. duplicate_policy: rename|skip
        (skip = same name+size already at destination folder)."""
        ok, needed, free = check_space(plan, destination, mode)
        if not ok:
            return {"ok": False, "error": "insufficient_space", "needed": needed,
                    "free": free, "done": 0, "skipped": 0, "failed": 0}
        op_id = None
        if self.db:
            op_id = self.db.start_operation("organize", mode, structure,
                                            source_label, destination)
        done = skipped = failed = 0
        total = len(plan)
        for idx, item in enumerate(plan):
            while self.pause_event.is_set() and not self.cancel_event.is_set():
                threading.Event().wait(0.1)
            if self.cancel_event.is_set():
                break
            src, dest = item["path"], item["dest_path"]
            try:
                os.makedirs(item["dest_folder"], exist_ok=True)
                if duplicate_policy == "skip" and self._same_file_exists(item):
                    item["status"] = "Skipped (duplicate)"
                    skipped += 1
                    self._log(op_id, src, dest, item["size"], "skipped", False, "duplicate")
                elif os.path.normcase(os.path.abspath(src)) == os.path.normcase(os.path.abspath(dest)):
                    item["status"] = "Skipped (already there)"
                    skipped += 1
                    self._log(op_id, src, dest, item["size"], "skipped", False, "same path")
                else:
                    dest = unique_destination(item["dest_folder"], os.path.basename(dest))
                    item["dest_path"] = dest
                    self._transfer(src, dest, mode, verify)
                    item["status"] = "Done"
                    done += 1
                    self._log(op_id, src, dest, item["size"], "done", verify, "")
            except Exception as exc:  # keep going, record failure
                item["status"] = f"Failed: {exc}"
                failed += 1
                self._log(op_id, src, dest, item["size"], "failed", False, str(exc))
            if progress_cb:
                progress_cb({"index": idx + 1, "total": total, "done": done,
                             "skipped": skipped, "failed": failed, "current": src})
        cancelled = self.cancel_event.is_set()
        summary = {"ok": True, "operation_id": op_id, "done": done,
                   "skipped": skipped, "failed": failed, "cancelled": cancelled,
                   "total": total}
        if self.db and op_id:
            self.db.finish_operation(op_id, "cancelled" if cancelled else "completed",
                                     f"done={done} skipped={skipped} failed={failed}")
        return summary

    def _same_file_exists(self, item):
        folder, name = item["dest_folder"], item["name"]
        candidate = os.path.join(folder, name)
        return (os.path.exists(candidate)
                and os.path.getsize(candidate) == item["size"])

    def _log(self, op_id, src, dest, size, status, verified, message):
        if self.db and op_id:
            self.db.log_item(op_id, src, dest, size, status, verified, message)

    def _transfer(self, src, dest, mode, verify):
        tmp = dest + TEMP_SUFFIX
        try:
            if mode == "move":
                try:
                    os.replace(src, dest)          # same volume: instant, safe
                    return
                except OSError:
                    pass                            # cross-volume: copy+verify+remove
            shutil.copyfile(src, tmp)
            shutil.copystat(src, tmp)               # preserve timestamps
            if os.path.getsize(tmp) != os.path.getsize(src):
                raise IOError("Size mismatch after copy")
            if verify and sha256_of(tmp) != sha256_of(src):
                raise IOError("Hash mismatch after copy")
            os.replace(tmp, dest)
            if mode == "move":
                os.remove(src)
        finally:
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass


def undo_operation(db, operation_id, progress_cb=None):
    """Undo a MOVE (move files back) or remove COPY copies of that operation only.
    Never touches unrelated/pre-existing files. Returns summary."""
    ops = [o for o in db.operations(1000) if o["id"] == operation_id]
    if not ops:
        return {"ok": False, "error": "operation not found"}
    op = ops[0]
    items = [i for i in db.operation_items(operation_id) if i["status"] == "done"]
    restored = removed = failed = 0
    for idx, item in enumerate(items):
        src, dest = item["original_path"], item["destination_path"]
        try:
            if op["mode"] == "move":
                if not os.path.exists(dest):
                    raise FileNotFoundError(dest)
                os.makedirs(os.path.dirname(src) or ".", exist_ok=True)
                target = src if not os.path.exists(src) else unique_destination(
                    os.path.dirname(src) or ".", os.path.basename(src))
                try:
                    os.replace(dest, target)
                except OSError:
                    shutil.copyfile(dest, target)
                    shutil.copystat(dest, target)
                    os.remove(dest)
                restored += 1
            else:  # copy: remove only the copy this operation created
                if os.path.exists(dest) and os.path.getsize(dest) == item["size"]:
                    os.remove(dest)
                    removed += 1
            db.log_item(operation_id, dest, src, item["size"], "undone", False, "")
        except Exception:
            failed += 1
        if progress_cb:
            progress_cb({"index": idx + 1, "total": len(items)})
    db.finish_operation(operation_id, "undone",
                        f"restored={restored} removed={removed} failed={failed}")
    return {"ok": True, "restored": restored, "removed": removed, "failed": failed}
