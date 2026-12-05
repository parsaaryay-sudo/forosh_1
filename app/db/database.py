"""SQLite layer: schema, connection, backups. Dates are stored as ISO Jalali strings (1405-09-01)."""
from __future__ import annotations
import os
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

from app.version import APP_NAME

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS branches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    sort_order INTEGER NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS sellers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    branch_id INTEGER NOT NULL REFERENCES branches(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    sort_order INTEGER NOT NULL DEFAULT 0,
    UNIQUE(branch_id, name)
);
CREATE TABLE IF NOT EXISTS daily_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    branch_id INTEGER NOT NULL REFERENCES branches(id) ON DELETE CASCADE,
    date TEXT NOT NULL,                       -- ISO Jalali: 1405-09-01
    glass_deduction REAL NOT NULL DEFAULT 0,
    note TEXT NOT NULL DEFAULT '',
    UNIQUE(branch_id, date)
);
CREATE INDEX IF NOT EXISTS idx_daily_branch_date ON daily_records(branch_id, date);
CREATE INDEX IF NOT EXISTS idx_daily_date ON daily_records(date);
CREATE TABLE IF NOT EXISTS seller_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    record_id INTEGER NOT NULL REFERENCES daily_records(id) ON DELETE CASCADE,
    seller_id INTEGER NOT NULL REFERENCES sellers(id) ON DELETE CASCADE,
    amount REAL,
    customers INTEGER,
    UNIQUE(record_id, seller_id)
);
CREATE INDEX IF NOT EXISTS idx_entries_record ON seller_entries(record_id);
CREATE INDEX IF NOT EXISTS idx_entries_seller ON seller_entries(seller_id);
CREATE TABLE IF NOT EXISTS month_seller (      -- which sellers participate in which month of a branch
    branch_id INTEGER NOT NULL REFERENCES branches(id) ON DELETE CASCADE,
    ym TEXT NOT NULL,                          -- '1405-09'
    seller_id INTEGER NOT NULL REFERENCES sellers(id) ON DELETE CASCADE,
    PRIMARY KEY (branch_id, ym, seller_id)
);
CREATE TABLE IF NOT EXISTS month_targets (
    branch_id INTEGER NOT NULL,                -- 0 = all branches
    ym TEXT NOT NULL,
    target REAL NOT NULL,
    PRIMARY KEY (branch_id, ym)
);
"""


def app_data_dir() -> Path:
    base = os.environ.get("APPDATA")
    if not base:  # non-Windows (dev / tests)
        base = os.path.join(Path.home(), ".local", "share")
    p = Path(base) / APP_NAME
    p.mkdir(parents=True, exist_ok=True)
    return p


def default_db_path() -> Path:
    return app_data_dir() / "sales.db"


def backups_dir() -> Path:
    p = app_data_dir() / "backups"
    p.mkdir(parents=True, exist_ok=True)
    return p


class Database:
    def __init__(self, path: str | Path | None = None):
        self.path = str(path) if path else str(default_db_path())
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.execute("PRAGMA journal_mode = WAL")
        self.conn.executescript(SCHEMA)
        self.conn.execute("INSERT OR IGNORE INTO meta(key,value) VALUES('schema_version',?)",
                          (str(SCHEMA_VERSION),))
        self.conn.commit()

    # -- transaction helper: every change is committed immediately (auto-save)
    def execute(self, sql: str, params=()):
        cur = self.conn.execute(sql, params)
        self.conn.commit()
        return cur

    def query(self, sql: str, params=()):
        return self.conn.execute(sql, params).fetchall()

    def one(self, sql: str, params=()):
        return self.conn.execute(sql, params).fetchone()

    def get_meta(self, key: str, default: str | None = None) -> str | None:
        r = self.one("SELECT value FROM meta WHERE key=?", (key,))
        return r["value"] if r else default

    def set_meta(self, key: str, value: str):
        self.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                     (key, value))

    def close(self):
        try:
            self.conn.commit()
            self.conn.close()
        except sqlite3.Error:
            pass

    # ---- backups -------------------------------------------------------------------------
    def backup(self, dest_dir: Path | None = None, keep: int = 30, tag: str = "") -> Path:
        dest_dir = Path(dest_dir) if dest_dir else backups_dir()
        dest_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        out = dest_dir / f"sales-{stamp}{('-' + tag) if tag else ''}.db"
        dst = sqlite3.connect(str(out))
        with dst:
            self.conn.backup(dst)
        dst.close()
        files = sorted(dest_dir.glob("sales-*.db"))
        for old in files[:-keep]:
            try:
                old.unlink()
            except OSError:
                pass
        return out

    def daily_backup_if_needed(self, dest_dir: Path | None = None, keep: int = 30) -> Path | None:
        today = datetime.now().strftime("%Y-%m-%d")
        if self.get_meta("last_backup_day") == today:
            return None
        out = self.backup(dest_dir, keep)
        self.set_meta("last_backup_day", today)
        return out

    @staticmethod
    def list_backups(dest_dir: Path | None = None) -> list[Path]:
        d = Path(dest_dir) if dest_dir else backups_dir()
        return sorted(d.glob("sales-*.db"), reverse=True)

    def restore(self, backup_file: str | Path) -> None:
        """Replace the live DB with a backup (a safety copy of the current DB is made first)."""
        self.backup(tag="before-restore")
        self.conn.commit()
        self.conn.close()
        for ext in ("-wal", "-shm"):
            try:
                os.remove(self.path + ext)
            except OSError:
                pass
        shutil.copyfile(str(backup_file), self.path)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(SCHEMA)
        self.conn.commit()
