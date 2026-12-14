"""Duplicate detection: name + size + SHA-256. Never deletes anything."""
import os
from collections import defaultdict

from .organizer import sha256_of


def find_duplicates(entries, hash_files=True, progress_cb=None):
    """Return dict(exact=[groups], same_name=[groups]).
    exact group: {hash, size, files:[paths]}; same_name: {name, files:[entries]}."""
    by_size = defaultdict(list)
    for e in entries:
        if e["size"] > 0:
            by_size[e["size"]].append(e)
    exact = []
    candidates = [group for group in by_size.values() if len(group) > 1]
    total = sum(len(g) for g in candidates)
    done = 0
    for group in candidates:
        if hash_files:
            by_hash = defaultdict(list)
            for e in group:
                try:
                    by_hash[sha256_of(e["path"])].append(e)
                except OSError:
                    pass
                done += 1
                if progress_cb:
                    progress_cb({"index": done, "total": total, "current": e["path"]})
            for h, files in by_hash.items():
                if len(files) > 1:
                    exact.append({"hash": h, "size": files[0]["size"],
                                  "files": [f["path"] for f in files]})
        else:
            exact.append({"hash": "", "size": group[0]["size"],
                          "files": [f["path"] for f in group]})
    by_name = defaultdict(list)
    for e in entries:
        by_name[e["name"].lower()].append(e)
    same_name = []
    for name, files in by_name.items():
        if len(files) > 1 and len({f["size"] for f in files}) > 1:
            same_name.append({"name": files[0]["name"],
                              "files": [{"path": f["path"], "size": f["size"]} for f in files]})
    exact.sort(key=lambda g: -g["size"] * len(g["files"]))
    return {"exact": exact, "same_name": same_name,
            "wasted": sum(g["size"] * (len(g["files"]) - 1) for g in exact)}
