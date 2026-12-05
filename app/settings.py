"""User settings stored as JSON in %APPDATA%/ParfumSales/settings.json."""
from __future__ import annotations
import hashlib
import hmac
import json
import os
import secrets
from app.db.database import app_data_dir

# value in rials -> used for unit conversion between "entered unit" and "display unit"
UNIT_RIAL = {"ریال": 1, "تومان": 10, "هزار تومان": 10_000, "میلیون تومان": 10_000_000}

DEFAULTS = {
    "theme": "light",
    "data_unit": "تومان",        # unit in which the numbers are typed / stored
    "display_unit": "تومان",     # unit used when showing money
    "fa_digits": True,
    "outlier_factor": 5.0,
    "password_hash": "",
    "password_salt": "",
    "last_branch": 0,
    "window_geometry": "",
}


class Settings:
    def __init__(self, path: str | None = None):
        self.path = path or str(app_data_dir() / "settings.json")
        self.data = dict(DEFAULTS)
        try:
            with open(self.path, encoding="utf-8") as f:
                self.data.update(json.load(f))
        except (OSError, ValueError):
            pass

    def __getitem__(self, k):
        return self.data.get(k, DEFAULTS.get(k))

    def __setitem__(self, k, v):
        self.data[k] = v
        self.save()

    def save(self):
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.path)

    # ---- unit helpers
    def unit_factor(self) -> float:
        return UNIT_RIAL[self["data_unit"]] / UNIT_RIAL[self["display_unit"]]

    # ---- password (optional app lock)
    def has_password(self) -> bool:
        return bool(self["password_hash"])

    def set_password(self, pw: str | None):
        if not pw:
            self.data["password_hash"] = ""
            self.data["password_salt"] = ""
        else:
            salt = secrets.token_hex(16)
            self.data["password_salt"] = salt
            self.data["password_hash"] = self._hash(pw, salt)
        self.save()

    def check_password(self, pw: str) -> bool:
        return hmac.compare_digest(self._hash(pw, self["password_salt"]), self["password_hash"])

    @staticmethod
    def _hash(pw: str, salt: str) -> str:
        return hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), bytes.fromhex(salt or "00"), 200_000).hex()
