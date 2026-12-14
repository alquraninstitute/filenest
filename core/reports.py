"""Branded report generation: CSV / TXT / JSON / HTML (PDF via Qt print in GUI)."""
import csv
import html
import io
import json
import os
import time
from collections import Counter, defaultdict

BRAND_LINE = "FileNest — Developed by MEEM ONLINE ACADEMY"
COPYRIGHT = "© 2026 MEEM ONLINE ACADEMY. All Rights Reserved."


def summarize(entries, plan=None, result=None, source="", destination=""):
    by_cat, by_ext = Counter(), Counter()
    size_cat, size_ext, size_folder = defaultdict(int), defaultdict(int), defaultdict(int)
    for e in entries:
        by_cat[e["category"]] += 1
        by_ext[e["ext"] or "(none)"] += 1
        size_cat[e["category"]] += e["size"]
        size_ext[e["ext"] or "(none)"] += e["size"]
        size_folder[os.path.dirname(e["path"])] += e["size"]
    return {
        "brand": BRAND_LINE, "copyright": COPYRIGHT,
        "generated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "source": source, "destination": destination,
        "total_files": len(entries),
        "total_size": sum(e["size"] for e in entries),
        "by_category": dict(by_cat.most_common()),
        "by_extension": dict(by_ext.most_common()),
        "size_by_category": dict(sorted(size_cat.items(), key=lambda kv: -kv[1])),
        "size_by_extension": dict(sorted(size_ext.items(), key=lambda kv: -kv[1])),
        "size_by_folder": dict(sorted(size_folder.items(), key=lambda kv: -kv[1])[:50]),
        "largest": [{"path": e["path"], "size": e["size"]} for e in
                    sorted(entries, key=lambda x: -x["size"])[:20]],
        "unknown_extensions": sorted({e["ext"] for e in entries
                                      if e["category"].startswith("Other") and e["ext"]}),
        "result": result or {},
        "files": [{"name": (p or e)["name"], "extension": e["ext"],
                   "category": e["category"], "original": e["path"],
                   "destination": (p or {}).get("dest_path", ""),
                   "size": e["size"], "status": (p or e).get("status", "")}
                  for e, p in zip(entries, plan or [None] * len(entries))],
    }


def to_txt(s):
    from .drives import human_size
    lines = [BRAND_LINE, "Organize Everything. Find Anything.",
             f"Generated: {s['generated']}", f"Source: {s['source']}",
             f"Destination: {s['destination']}",
             f"Total files: {s['total_files']}  Total size: {human_size(s['total_size'])}",
             "", "By category:"]
    lines += [f"  {k}: {v} files, {human_size(s['size_by_category'].get(k, 0))}"
              for k, v in s["by_category"].items()]
    if s["result"]:
        lines += ["", f"Operation result: {s['result']}"]
    lines += ["", COPYRIGHT]
    return "\n".join(lines)


def to_csv(s):
    out = io.StringIO()
    out.write(f"# {BRAND_LINE}\n# Generated: {s['generated']}\n")
    w = csv.writer(out)
    w.writerow(["File Name", "Extension", "Category", "Original Location",
                "Destination Location", "Size (bytes)", "Status"])
    for f in s["files"]:
        w.writerow([f["name"], f["extension"], f["category"], f["original"],
                    f["destination"], f["size"], f["status"]])
    out.write(f"# {COPYRIGHT}\n")
    return out.getvalue()


def to_html(s):
    from .drives import human_size
    rows = "".join(
        f"<tr><td>{html.escape(f['name'])}</td><td>{html.escape(f['extension'])}</td>"
        f"<td>{html.escape(f['category'])}</td><td>{html.escape(f['original'])}</td>"
        f"<td>{html.escape(f['destination'])}</td><td>{human_size(f['size'])}</td>"
        f"<td>{html.escape(str(f['status']))}</td></tr>" for f in s["files"][:2000])
    cats = "".join(f"<tr><td>{html.escape(k)}</td><td>{v}</td>"
                   f"<td>{human_size(s['size_by_category'].get(k, 0))}</td></tr>"
                   for k, v in s["by_category"].items())
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>FileNest Report</title>
<style>body{{font-family:Segoe UI,Arial;background:#FBFAF6;color:#172B43;margin:32px}}
h1{{color:#092B4D}} .gold{{color:#B8860B}} table{{border-collapse:collapse;width:100%;background:#fff}}
th{{background:#092B4D;color:#F7D889;padding:8px;text-align:left}} td{{padding:6px;border-bottom:1px solid #e5e0d0}}
footer{{margin-top:24px;color:#174875}}</style></head><body>
<h1>FileNest <span class="gold">Report</span></h1>
<p><b>{BRAND_LINE}</b><br>Organize Everything. Find Anything.<br>
Generated: {s['generated']}<br>Source: {html.escape(str(s['source']))}<br>
Destination: {html.escape(str(s['destination']))}<br>
Total files: {s['total_files']} &middot; Total size: {human_size(s['total_size'])}</p>
<h2>By Category</h2><table><tr><th>Category</th><th>Files</th><th>Size</th></tr>{cats}</table>
<h2>Files</h2><table><tr><th>Name</th><th>Ext</th><th>Category</th><th>Original</th>
<th>Destination</th><th>Size</th><th>Status</th></tr>{rows}</table>
<footer>{BRAND_LINE}<br>{COPYRIGHT}</footer></body></html>"""


def write_report(summary, folder, fmt="html"):
    os.makedirs(folder, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    path = os.path.join(folder, f"FileNest-Report-{stamp}.{fmt}")
    content = {"txt": to_txt, "csv": to_csv, "html": to_html}.get(fmt)
    text = content(summary) if content else json.dumps(summary, ensure_ascii=False, indent=2)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path
