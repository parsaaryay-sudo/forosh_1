"""Data access + month auto-creation. All writes commit immediately (auto-save)."""
from __future__ import annotations
from app.core import jalali
from app.db.database import Database
from app.services.calculations import DayData


class Repository:
    def __init__(self, db: Database):
        self.db = db

    # ---------------- branches ----------------
    def branches(self, only_active: bool = True):
        q = "SELECT * FROM branches" + (" WHERE active=1" if only_active else "") + " ORDER BY sort_order, id"
        return self.db.query(q)

    def add_branch(self, name: str) -> int:
        name = name.strip()
        r = self.db.one("SELECT id FROM branches WHERE name=?", (name,))
        if r:
            self.db.execute("UPDATE branches SET active=1 WHERE id=?", (r["id"],))
            return r["id"]
        n = self.db.one("SELECT COALESCE(MAX(sort_order),0)+1 n FROM branches")["n"]
        return self.db.execute("INSERT INTO branches(name,sort_order) VALUES(?,?)", (name, n)).lastrowid

    def rename_branch(self, branch_id: int, name: str):
        self.db.execute("UPDATE branches SET name=? WHERE id=?", (name.strip(), branch_id))

    def set_branch_active(self, branch_id: int, active: bool):
        self.db.execute("UPDATE branches SET active=? WHERE id=?", (int(active), branch_id))

    def delete_branch(self, branch_id: int):
        self.db.execute("DELETE FROM branches WHERE id=?", (branch_id,))

    # ---------------- sellers ----------------
    def sellers(self, branch_id: int, only_active: bool = False):
        q = "SELECT * FROM sellers WHERE branch_id=?" + (" AND active=1" if only_active else "") + " ORDER BY sort_order, id"
        return self.db.query(q, (branch_id,))

    def add_seller(self, branch_id: int, name: str, active: bool = True) -> int:
        name = name.strip()
        r = self.db.one("SELECT id FROM sellers WHERE branch_id=? AND name=?", (branch_id, name))
        if r:
            return r["id"]
        n = self.db.one("SELECT COALESCE(MAX(sort_order),0)+1 n FROM sellers WHERE branch_id=?", (branch_id,))["n"]
        return self.db.execute("INSERT INTO sellers(branch_id,name,active,sort_order) VALUES(?,?,?,?)",
                               (branch_id, name, int(active), n)).lastrowid

    def rename_seller(self, seller_id: int, name: str):
        self.db.execute("UPDATE sellers SET name=? WHERE id=?", (name.strip(), seller_id))

    def set_seller_active(self, seller_id: int, active: bool):
        self.db.execute("UPDATE sellers SET active=? WHERE id=?", (int(active), seller_id))

    def delete_seller(self, seller_id: int):
        self.db.execute("DELETE FROM sellers WHERE id=?", (seller_id,))

    def month_sellers(self, branch_id: int, ym: str):
        """Sellers that belong to this branch-month (explicit membership, or any seller with data)."""
        return self.db.query(
            """SELECT s.* FROM sellers s WHERE s.branch_id=? AND (
                 s.id IN (SELECT seller_id FROM month_seller WHERE branch_id=? AND ym=?)
                 OR s.id IN (SELECT e.seller_id FROM seller_entries e JOIN daily_records r ON r.id=e.record_id
                             WHERE r.branch_id=? AND r.date LIKE ?))
               ORDER BY s.sort_order, s.id""",
            (branch_id, branch_id, ym, branch_id, ym + "-%"))

    def add_month_seller(self, branch_id: int, ym: str, seller_id: int):
        self.db.execute("INSERT OR IGNORE INTO month_seller(branch_id,ym,seller_id) VALUES(?,?,?)",
                        (branch_id, ym, seller_id))

    def remove_month_seller(self, branch_id: int, ym: str, seller_id: int):
        self.db.execute("DELETE FROM month_seller WHERE branch_id=? AND ym=? AND seller_id=?",
                        (branch_id, ym, seller_id))

    # ---------------- month creation ----------------
    def month_exists(self, branch_id: int, year: int, month: int) -> bool:
        ym = f"{year:04d}-{month:02d}"
        r = self.db.one("SELECT 1 FROM daily_records WHERE branch_id=? AND date LIKE ? LIMIT 1",
                        (branch_id, ym + "-%"))
        return r is not None

    def ensure_month(self, branch_id: int, year: int, month: int) -> bool:
        """Create all day rows of the month for a branch. Active sellers of the previous month carry over.
        Returns True if anything was created."""
        ym = f"{year:04d}-{month:02d}"
        created = False
        if not self.month_exists(branch_id, year, month):
            created = True
        dates = jalali.month_dates(year, month)
        with self.db.conn:
            cur = self.db.conn
            for d in dates:
                cur.execute("INSERT OR IGNORE INTO daily_records(branch_id,date) VALUES(?,?)", (branch_id, d))
            # sellers participating in this month
            have = cur.execute("SELECT 1 FROM month_seller WHERE branch_id=? AND ym=? LIMIT 1", (branch_id, ym)).fetchone()
            if not have:
                py, pm = jalali.prev_month(year, month)
                pym = f"{py:04d}-{pm:02d}"
                prev = cur.execute("""SELECT s.id FROM sellers s WHERE s.branch_id=? AND s.active=1 AND s.id IN
                        (SELECT seller_id FROM month_seller WHERE branch_id=? AND ym=?)""",
                                   (branch_id, branch_id, pym)).fetchall()
                ids = [r["id"] for r in prev] or [r["id"] for r in cur.execute(
                    "SELECT id FROM sellers WHERE branch_id=? AND active=1", (branch_id,)).fetchall()]
                for sid in ids:
                    cur.execute("INSERT OR IGNORE INTO month_seller(branch_id,ym,seller_id) VALUES(?,?,?)",
                                (branch_id, ym, sid))
        return created

    def ensure_current_month_all(self) -> list[tuple[int, int, int]]:
        y, m, _ = jalali.today()
        made = []
        for b in self.branches():
            if self.ensure_month(b["id"], y, m):
                made.append((b["id"], y, m))
        return made

    def ensure_year(self, branch_id: int, year: int):
        for m in range(1, 13):
            self.ensure_month(branch_id, year, m)

    # ---------------- reading ----------------
    def load_days(self, branch_id: int, start_iso: str, end_iso: str) -> list[DayData]:
        recs = self.db.query("SELECT * FROM daily_records WHERE branch_id=? AND date BETWEEN ? AND ? ORDER BY date",
                             (branch_id, start_iso, end_iso))
        days = {r["id"]: DayData(r["date"], r["glass_deduction"], r["note"]) for r in recs}
        if days:
            ents = self.db.query(
                """SELECT e.* FROM seller_entries e JOIN daily_records r ON r.id=e.record_id
                   WHERE r.branch_id=? AND r.date BETWEEN ? AND ?""", (branch_id, start_iso, end_iso))
            for e in ents:
                days[e["record_id"]].entries[e["seller_id"]] = (e["amount"], e["customers"])
        return list(days.values())

    def load_month(self, branch_id: int, year: int, month: int) -> list[DayData]:
        ds = jalali.month_dates(year, month)
        return self.load_days(branch_id, ds[0], ds[-1])

    def load_year(self, branch_id: int, year: int) -> list[DayData]:
        return self.load_days(branch_id, f"{year:04d}-01-01", f"{year:04d}-12-31")

    def years(self) -> list[int]:
        rows = self.db.query("SELECT DISTINCT substr(date,1,4) y FROM daily_records ORDER BY y")
        ys = [int(r["y"]) for r in rows]
        cy = jalali.today()[0]
        if cy not in ys:
            ys.append(cy)
        return sorted(ys)

    def all_seller_names(self, branch_id: int) -> dict[int, str]:
        return {r["id"]: r["name"] for r in self.sellers(branch_id)}

    # ---------------- writing ----------------
    def _record_id(self, branch_id: int, date: str) -> int:
        r = self.db.one("SELECT id FROM daily_records WHERE branch_id=? AND date=?", (branch_id, date))
        if r:
            return r["id"]
        return self.db.execute("INSERT INTO daily_records(branch_id,date) VALUES(?,?)", (branch_id, date)).lastrowid

    def set_entry(self, branch_id: int, date: str, seller_id: int, amount: float | None, customers: int | None):
        rid = self._record_id(branch_id, date)
        if amount is None and customers is None:
            self.db.execute("DELETE FROM seller_entries WHERE record_id=? AND seller_id=?", (rid, seller_id))
        else:
            self.db.execute(
                """INSERT INTO seller_entries(record_id,seller_id,amount,customers) VALUES(?,?,?,?)
                   ON CONFLICT(record_id,seller_id) DO UPDATE SET amount=excluded.amount, customers=excluded.customers""",
                (rid, seller_id, amount, customers))
        self.add_month_seller(branch_id, date[:7], seller_id)

    def set_glass(self, branch_id: int, date: str, value: float):
        rid = self._record_id(branch_id, date)
        self.db.execute("UPDATE daily_records SET glass_deduction=? WHERE id=?", (value or 0, rid))

    def set_note(self, branch_id: int, date: str, note: str):
        rid = self._record_id(branch_id, date)
        self.db.execute("UPDATE daily_records SET note=? WHERE id=?", (note, rid))

    def clear_day(self, branch_id: int, date: str):
        rid = self._record_id(branch_id, date)
        with self.db.conn:
            self.db.conn.execute("DELETE FROM seller_entries WHERE record_id=?", (rid,))
            self.db.conn.execute("UPDATE daily_records SET glass_deduction=0, note='' WHERE id=?", (rid,))

    def copy_day(self, branch_id: int, src: str, dst: str):
        s = self._record_id(branch_id, src)
        d = self._record_id(branch_id, dst)
        with self.db.conn:
            c = self.db.conn
            c.execute("DELETE FROM seller_entries WHERE record_id=?", (d,))
            c.execute("INSERT INTO seller_entries(record_id,seller_id,amount,customers) "
                      "SELECT ?,seller_id,amount,customers FROM seller_entries WHERE record_id=?", (d, s))
            c.execute("UPDATE daily_records SET glass_deduction=(SELECT glass_deduction FROM daily_records WHERE id=?) WHERE id=?",
                      (s, d))

    # ---------------- targets ----------------
    def set_target(self, branch_id: int, ym: str, target: float):
        self.db.execute("""INSERT INTO month_targets(branch_id,ym,target) VALUES(?,?,?)
                           ON CONFLICT(branch_id,ym) DO UPDATE SET target=excluded.target""", (branch_id, ym, target))

    def get_target(self, branch_id: int, ym: str) -> float | None:
        r = self.db.one("SELECT target FROM month_targets WHERE branch_id=? AND ym=?", (branch_id, ym))
        return r["target"] if r else None
