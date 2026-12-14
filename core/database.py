"""SQLite storage: settings, custom extensions, transaction log, reports."""
import json
import os
import sqlite3
import sys
import time


def app_data_dir():
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        path = os.path.join(base, "FileNest")
    else:
        path = os.path.join(os.path.expanduser("~"), ".filenest")
    os.makedirs(path, exist_ok=True)
    return path


class Database:
    def __init__(self, path=None):
        self.path = path or os.path.join(app_data_dir(), "filenest.db")
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._create()

    def _create(self):
        c = self.conn
        c.executescript("""
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE IF NOT EXISTS custom_extensions(
            ext TEXT PRIMARY KEY, category TEXT, folder TEXT);
        CREATE TABLE IF NOT EXISTS operations(
            id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, mode TEXT,
            structure TEXT, source TEXT, destination TEXT,
            started REAL, finished REAL, status TEXT, summary TEXT);
        CREATE TABLE IF NOT EXISTS operation_items(
            id INTEGER PRIMARY KEY AUTOINCREMENT, operation_id INTEGER,
            original_path TEXT, destination_path TEXT, size INTEGER,
            status TEXT, verified INTEGER, message TEXT);
        CREATE TABLE IF NOT EXISTS reports(
            id INTEGER PRIMARY KEY AUTOINCREMENT, created REAL,
            title TEXT, path TEXT, summary TEXT);
        """)
        c.commit()

    # settings -------------------------------------------------------------
    def get_setting(self, key, default=None):
        row = self.conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        if row is None:
            return default
        try:
            return json.loads(row["value"])
        except (ValueError, TypeError):
            return row["value"]

    def set_setting(self, key, value):
        self.conn.execute("INSERT INTO settings(key,value) VALUES(?,?) "
                          "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                          (key, json.dumps(value)))
        self.conn.commit()

    def all_settings(self):
        return {r["key"]: self.get_setting(r["key"]) for r in
                self.conn.execute("SELECT key FROM settings")}

    # custom extensions ----------------------------------------------------
    def custom_map(self):
        return {r["ext"]: (r["category"], r["folder"]) for r in
                self.conn.execute("SELECT * FROM custom_extensions")}

    def set_custom(self, ext, category, folder):
        ext = ext.lower()
        if not ext.startswith("."):
            ext = "." + ext
        self.conn.execute("INSERT INTO custom_extensions(ext,category,folder) VALUES(?,?,?) "
                          "ON CONFLICT(ext) DO UPDATE SET category=excluded.category, folder=excluded.folder",
                          (ext, category, folder))
        self.conn.commit()

    def delete_custom(self, ext):
        self.conn.execute("DELETE FROM custom_extensions WHERE ext=?", (ext.lower(),))
        self.conn.commit()

    # operations / transaction log ----------------------------------------
    def start_operation(self, kind, mode, structure, source, destination):
        cur = self.conn.execute(
            "INSERT INTO operations(kind,mode,structure,source,destination,started,status) "
            "VALUES(?,?,?,?,?,?,?)",
            (kind, mode, structure, source, destination, time.time(), "running"))
        self.conn.commit()
        return cur.lastrowid

    def log_item(self, operation_id, original, destination, size, status, verified, message=""):
        self.conn.execute(
            "INSERT INTO operation_items(operation_id,original_path,destination_path,size,status,verified,message) "
            "VALUES(?,?,?,?,?,?,?)",
            (operation_id, original, destination, size, status, 1 if verified else 0, message))
        self.conn.commit()

    def finish_operation(self, operation_id, status, summary):
        self.conn.execute("UPDATE operations SET finished=?, status=?, summary=? WHERE id=?",
                          (time.time(), status, summary, operation_id))
        self.conn.commit()

    def operations(self, limit=100):
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM operations ORDER BY id DESC LIMIT ?", (limit,))]

    def operation_items(self, operation_id):
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM operation_items WHERE operation_id=?", (operation_id,))]

    def unfinished_operations(self):
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM operations WHERE status='running' ORDER BY id DESC")]

    def add_report(self, title, path, summary):
        self.conn.execute("INSERT INTO reports(created,title,path,summary) VALUES(?,?,?,?)",
                          (time.time(), title, path, summary))
        self.conn.commit()

    def reports(self, limit=100):
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM reports ORDER BY id DESC LIMIT ?", (limit,))]

    def close(self):
        self.conn.close()
