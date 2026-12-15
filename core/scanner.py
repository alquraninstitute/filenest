"""Recursive scanner: background-friendly, pause/resume/cancel, loop-safe."""
import os
import threading
import time

from .classifier import build_map, classify
from .safety import PROTECTED_NAMES, is_inside


class Scanner:
    def __init__(self, sources, exclude_dirs=None, custom=None, follow_symlinks=False,
                 recursive=True):
        self.sources = [str(s) for s in sources]
        self.exclude_dirs = [os.path.abspath(str(d)) for d in (exclude_dirs or [])]
        self.ext_map = build_map(custom)
        self.follow_symlinks = follow_symlinks
        self.recursive = recursive   # False = only the chosen folder, no sub-folders
        self.pause_event = threading.Event()   # set = paused
        self.cancel_event = threading.Event()
        self.entries = []
        self.errors = []
        self.folders_scanned = 0
        self.total_size = 0
        self.started_at = None

    def pause(self):
        self.pause_event.set()

    def resume(self):
        self.pause_event.clear()

    def cancel(self):
        self.cancel_event.set()
        self.pause_event.clear()

    def _wait_if_paused(self):
        while self.pause_event.is_set() and not self.cancel_event.is_set():
            time.sleep(0.1)

    def _excluded(self, path):
        return any(is_inside(path, d) for d in self.exclude_dirs)

    def run(self, progress_cb=None):
        """Scan all sources. progress_cb(dict) called periodically.
        Returns dict(entries, errors, folders, total_size, cancelled, elapsed)."""
        self.started_at = time.time()
        visited_dirs = set()
        stack = []
        for src in self.sources:
            if os.path.isfile(src):
                self._add_file(src)
            elif os.path.isdir(src):
                stack.append((src, 0))
            else:
                self.errors.append({"path": src, "error": "Source not found"})
        last_report = 0.0
        while stack:
            if self.cancel_event.is_set():
                break
            self._wait_if_paused()
            if self.cancel_event.is_set():
                break
            current, depth = stack.pop()
            try:
                real = os.path.realpath(current)
            except OSError:
                real = current
            if real in visited_dirs:      # junction / loop protection
                continue
            visited_dirs.add(real)
            if self._excluded(current):
                continue
            self.folders_scanned += 1
            try:
                with os.scandir(current) as it:
                    children = list(it)
            except (PermissionError, OSError) as exc:
                self.errors.append({"path": current, "error": str(exc)})
                continue
            for child in children:
                if self.cancel_event.is_set():
                    break
                try:
                    is_link = child.is_symlink()
                    if child.is_dir(follow_symlinks=False):
                        if is_link and not self.follow_symlinks:
                            continue
                        if not self.recursive:
                            continue   # Easy Way: sirf chuna hua folder
                        if (depth == 0 and child.name.lower() in PROTECTED_NAMES
                                and os.path.dirname(os.path.abspath(current))
                                == os.path.abspath(current)):
                            continue   # poori drive search: system folders chhod dein
                        if not self._excluded(child.path):
                            stack.append((child.path, depth + 1))
                    elif child.is_file(follow_symlinks=False):
                        if is_link and not self.follow_symlinks:
                            continue
                        self._add_file(child.path)
                except OSError as exc:
                    self.errors.append({"path": child.path, "error": str(exc)})
            now = time.time()
            if progress_cb and now - last_report > 0.2:
                last_report = now
                progress_cb(self._progress(current))
        if progress_cb:
            progress_cb(self._progress(""))
        return {"entries": self.entries, "errors": self.errors,
                "folders": self.folders_scanned, "total_size": self.total_size,
                "cancelled": self.cancel_event.is_set(),
                "elapsed": time.time() - self.started_at}

    def _progress(self, current):
        elapsed = max(time.time() - (self.started_at or time.time()), 0.001)
        return {"files": len(self.entries), "folders": self.folders_scanned,
                "total_size": self.total_size, "current": current,
                "errors": len(self.errors), "elapsed": elapsed,
                "speed": len(self.entries) / elapsed}

    def _add_file(self, path):
        try:
            st = os.stat(path)
        except OSError as exc:
            self.errors.append({"path": path, "error": str(exc)})
            return
        name = os.path.basename(path)
        info = classify(name, ext_map=self.ext_map)
        self.entries.append({
            "path": path, "name": name, "ext": info["ext"],
            "category": info["category"], "folder": info["folder"],
            "size": st.st_size, "mtime": st.st_mtime, "ctime": st.st_ctime,
            "status": "Ready",
        })
        self.total_size += st.st_size
