"""Drive detection (Windows + fallback)."""
import os
import shutil
import string
import sys

DRIVE_TYPES = {0: "Unknown", 1: "No root", 2: "Removable / USB", 3: "Fixed",
               4: "Network", 5: "CD/DVD", 6: "RAM disk"}


def list_drives():
    drives = []
    if sys.platform.startswith("win"):
        import ctypes
        mask = ctypes.windll.kernel32.GetLogicalDrives()
        for i, letter in enumerate(string.ascii_uppercase):
            if not (mask >> i) & 1:
                continue
            root = f"{letter}:\\"
            dtype = ctypes.windll.kernel32.GetDriveTypeW(root)
            label = ""
            fs = ""
            try:
                vol = ctypes.create_unicode_buffer(261)
                fsbuf = ctypes.create_unicode_buffer(261)
                if ctypes.windll.kernel32.GetVolumeInformationW(
                        root, vol, 261, None, None, None, fsbuf, 261):
                    label, fs = vol.value, fsbuf.value
            except Exception:
                pass
            drives.append(_info(root, label or f"Drive {letter}:",
                                DRIVE_TYPES.get(dtype, "Unknown"), fs))
    else:
        drives.append(_info("/", "Root", "Fixed", ""))
        home = os.path.expanduser("~")
        if home != "/":
            drives.append(_info(home, "Home", "Fixed", ""))
        for base in ("/media", "/mnt", "/run/media"):
            if os.path.isdir(base):
                for name in sorted(os.listdir(base)):
                    p = os.path.join(base, name)
                    if os.path.isdir(p):
                        drives.append(_info(p, name, "Removable / USB", ""))
    return [d for d in drives if d]


def _info(root, name, dtype, fs):
    try:
        usage = shutil.disk_usage(root)
    except OSError:
        return None
    return {"root": root, "name": name, "type": dtype, "filesystem": fs,
            "total": usage.total, "used": usage.used, "free": usage.free,
            "available": os.path.exists(root)}


def human_size(n):
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB", "TB", "PB"):
        if abs(n) < 1024 or unit == "PB":
            return f"{n:,.1f} {unit}" if unit != "B" else f"{int(n)} B"
        n /= 1024
