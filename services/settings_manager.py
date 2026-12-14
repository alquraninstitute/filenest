"""Settings service — thin wrapper over the SQLite settings store."""
from core.database import Database

DEFAULTS = {"structure": "category", "mode": "copy", "theme": "light",
            "verify": True, "confirm": True, "duplicates": "Keep both (rename)",
            "destination": ""}


class SettingsManager:
    def __init__(self, db=None):
        self.db = db or Database()

    def get(self, key):
        return self.db.get_setting(key, DEFAULTS.get(key))

    def set(self, key, value):
        self.db.set_setting(key, value)

    def all(self):
        merged = dict(DEFAULTS)
        merged.update(self.db.all_settings())
        return merged
