import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core import jalali, numbers
from app.db.database import Database
from app.services import calculations as C
from app.services import validation as V
from app.services.repository import Repository


class JalaliTests(unittest.TestCase):
    def test_month_lengths(self):
        self.assertEqual([jalali.days_in_month(1405, m) for m in range(1, 13)],
                         [31] * 6 + [30] * 5 + [29])
        self.assertEqual(jalali.days_in_month(1403, 12), 30)  # leap
        self.assertEqual(jalali.days_in_month(1405, 9), 30)

    def test_leap_years(self):
        for y in (1399, 1403, 1408):
            self.assertTrue(jalali.is_leap(y), y)
        for y in (1400, 1401, 1402, 1404, 1405):
            self.assertFalse(jalali.is_leap(y), y)

    def test_weekday_and_conversion(self):
        self.assertEqual(jalali.weekday_name(1405, 9, 1), "یکشنبه")
        self.assertEqual(jalali.weekday_name(1405, 9, 6), "جمعه")
        self.assertEqual(jalali.from_gregorian(jalali.to_gregorian(1405, 12, 29)), (1405, 12, 29))
        self.assertTrue(jalali.is_valid(1405, 9, 30))
        self.assertFalse(jalali.is_valid(1405, 9, 31))
        self.assertFalse(jalali.is_valid(1404, 12, 30))

    def test_iso(self):
        self.assertEqual(jalali.iso(1405, 9, 1), "1405-09-01")
        self.assertEqual(len(jalali.month_dates(1405, 12)), 29)


class NumberTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(numbers.parse_number("۱,۲۳۴,۵۰۰"), 1234500)
        self.assertEqual(numbers.parse_number("1٬234"), 1234)
        self.assertIsNone(numbers.parse_number("  "))
        with self.assertRaises(ValueError):
            numbers.parse_number("abc")

    def test_group(self):
        self.assertEqual(numbers.group(1234567), "1,234,567")
        self.assertEqual(numbers.group(1234567, fa=True), "۱,۲۳۴,۵۶۷")


class CalcTests(unittest.TestCase):
    def setUp(self):
        self.d1 = C.DayData("1405-09-01", glass=100, entries={1: (1000, 2), 2: (500, 1)})
        self.d2 = C.DayData("1405-09-02", glass=0, entries={1: (2000, 4), 2: (None, None)})
        self.d3 = C.DayData("1405-09-03")  # empty day

    def test_day_total(self):
        self.assertEqual(self.d1.total(), 1400)

    def test_month_summary(self):
        s = C.summarize_month([self.d1, self.d2, self.d3], {1: "الف", 2: "ب"})
        self.assertEqual(s.total_sales, 1400 + 2000)
        self.assertEqual(s.total_customers, 7)
        self.assertEqual(s.total_glass, 100)
        a, b = s.sellers
        self.assertEqual(a.amount, 3000)
        self.assertEqual(a.avg_per_customer, 500)
        self.assertEqual(a.presence_amount, 3400)       # both days count
        self.assertEqual(a.presence_days, 2)
        self.assertEqual(a.avg_daily, 1500)
        self.assertEqual(b.presence_amount, 1400)       # only day 1
        self.assertEqual(s.active_days, 2)
        self.assertEqual(s.best_day, ("1405-09-02", 2000))
        self.assertEqual(s.worst_day, ("1405-09-01", 1400))

    def test_no_division_by_zero(self):
        s = C.summarize_month([self.d3], {1: "الف"})
        self.assertEqual(s.avg_daily_sales, 0)
        self.assertEqual(s.sellers[0].avg_per_customer, 0)

    def test_growth(self):
        self.assertAlmostEqual(C.growth_pct(112, 100), 12)
        self.assertIsNone(C.growth_pct(5, 0))

    def test_weekday_avg(self):
        w = C.weekday_averages([self.d1, self.d2])
        self.assertEqual(w[1], 1400)   # یکشنبه
        self.assertEqual(w[2], 2000)   # دوشنبه


class ValidationTests(unittest.TestCase):
    def test_pair_warnings(self):
        self.assertTrue(V.validate_entry(1000, 0))
        self.assertTrue(V.validate_entry(0, 3))
        self.assertTrue(V.validate_entry(-5, 1))
        self.assertEqual(V.validate_entry(1000, 2), [])

    def test_outlier(self):
        self.assertTrue(V.validate_entry(10000, 1, typical_amount=1000))

    def test_duplicate_detection(self):
        d = C.DayData("1405-09-06", entries={1: (580916, 29), 2: (580916, 29), 3: (580917, 29)})
        kinds = [w.kind for w in V.scan_days([d], {1: "a", 2: "b", 3: "c"})]
        self.assertIn("duplicate", kinds)


class RepoTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tmp.name) / "t.db")
        self.repo = Repository(self.db)

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_ensure_month_and_carry_over(self):
        b = self.repo.add_branch("غرب")
        s1 = self.repo.add_seller(b, "علی")
        s2 = self.repo.add_seller(b, "رضا")
        self.repo.ensure_month(b, 1405, 8)
        self.repo.set_seller_active(s2, False)
        self.assertTrue(self.repo.ensure_month(b, 1405, 9))
        self.assertEqual(len(self.repo.load_month(b, 1405, 9)), 30)
        names = [r["name"] for r in self.repo.month_sellers(b, "1405-09")]
        self.assertEqual(names, ["علی"])                # inactive seller not carried over
        self.assertFalse(self.repo.ensure_month(b, 1405, 9))  # idempotent
        self.assertEqual(len(self.repo.load_month(b, 1405, 9)), 30)

    def test_entries_roundtrip(self):
        b = self.repo.add_branch("بازار")
        s = self.repo.add_seller(b, "علی")
        self.repo.ensure_month(b, 1405, 9)
        self.repo.set_entry(b, "1405-09-02", s, 5000, 3)
        self.repo.set_glass(b, "1405-09-02", 200)
        d = [x for x in self.repo.load_month(b, 1405, 9) if x.date == "1405-09-02"][0]
        self.assertEqual(d.total(), 4800)
        self.repo.copy_day(b, "1405-09-02", "1405-09-03")
        d3 = [x for x in self.repo.load_month(b, 1405, 9) if x.date == "1405-09-03"][0]
        self.assertEqual(d3.total(), 4800)
        self.repo.clear_day(b, "1405-09-02")
        d = [x for x in self.repo.load_month(b, 1405, 9) if x.date == "1405-09-02"][0]
        self.assertFalse(d.has_data())

    def test_backup_rotation_and_restore(self):
        b = self.repo.add_branch("x")
        bd = Path(self.tmp.name) / "bk"
        for _ in range(5):
            self.db.backup(bd, keep=3)
            import time; time.sleep(1.05)
        self.assertEqual(len(list(bd.glob("sales-*.db"))), 3)
        newest = sorted(bd.glob("sales-*.db"))[-1]
        self.repo.add_branch("y")
        self.db.restore(newest)
        self.assertEqual([r["name"] for r in self.repo.branches()], ["x"])


class ImportTests(unittest.TestCase):
    def test_import_sample(self):
        sample = Path(__file__).parent / "data" / "sample_azar_1405.xlsx"
        if not sample.exists():
            self.skipTest("sample not present")
        from app.services.excel_import import read_workbook, apply_import
        plan = read_workbook(str(sample))
        west = plan.sheets[0]
        self.assertEqual(len(west.days), 30)                     # day 31 of Azar rejected
        self.assertTrue(any("9/31" in i for i in west.issues))
        self.assertTrue(any(s.placeholder and not s.include for s in west.sellers))
        with tempfile.TemporaryDirectory() as t:
            db = Database(Path(t) / "i.db")
            repo = Repository(db)
            apply_import(repo, plan)
            b = [x for x in repo.branches() if x["name"] == "شهرک غرب"][0]
            days = repo.load_month(b["id"], 1405, 9)
            self.assertEqual(len(days), 30)
            d1 = [d for d in days if d.date == "1405-09-01"][0]
            self.assertEqual(d1.total(), 36550 + 65900 + 83700 + 78500 + 60700 - 2450)
            db.close()


if __name__ == "__main__":
    unittest.main()
