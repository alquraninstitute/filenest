"""FileNest safety rules: protected locations, path conflicts."""
import os
import sys

PROTECTED_NAMES = {"windows", "program files", "program files (x86)", "programdata",
                   "system volume information", "$recycle.bin", "recovery"}


def _norm(p):
    return os.path.normcase(os.path.abspath(str(p)))


def is_protected(path):
    """True for Windows system directories that must never be organized by default."""
    if sys.platform.startswith("win"):
        roots = [os.environ.get("SystemRoot", r"C:\Windows"),
                 os.environ.get("ProgramFiles", r"C:\Program Files"),
                 os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
                 os.environ.get("ProgramData", r"C:\ProgramData")]
        target = _norm(path)
        for r in roots:
            if r and (target == _norm(r) or target.startswith(_norm(r) + os.sep)):
                return True
    import re
    parts = [p.lower() for p in re.split(r"[\\/]+", str(path)) if p]
    # e.g. D:\Windows or any drive-root system folder
    if len(parts) >= 2 and parts[1] in PROTECTED_NAMES:
        return True
    return False


def is_inside(child, parent):
    c, p = _norm(child), _norm(parent)
    return c == p or c.startswith(p + os.sep)


def path_conflicts(sources, destination):
    """Return list of human-readable conflict warnings (empty = safe)."""
    warnings = []
    if not destination:
        return ["Destination folder is not selected."]
    dest = _norm(destination)
    for src in sources:
        s = _norm(src)
        if dest == s:
            warnings.append(f"Destination is the same as source: {src}")
        if is_protected(src):
            warnings.append(f"Protected system location selected: {src} — organizing it is blocked by default.")
    return warnings
