"""Headless smoke test: builds every page against a temp DB and the sample workbook.
Skipped automatically when PySide6 is not installed."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    from PySide6.QtWidgets import QApplication
    HAVE_QT = True
except Exception:
    HAVE_QT = False


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class UiSmoke(unittest.TestCase):
    def test_all_pages(self):
        from app.db.database import Database
        from app.services.excel_import import apply_import, read_workbook
        from app.settings import Settings
        from app.ui import theme
        from app.ui.context import AppContext
        from app.ui.main_window import MainWindow
        app = QApplication.instance() or QApplication([])
        theme.load_fonts()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            db = Database(Path(t) / "s.db")
            ctx = AppContext(db, Settings(str(Path(t) / "set.json")))
            sample = Path(__file__).parent / "data" / "sample_azar_1405.xlsx"
            apply_import(ctx.repo, read_workbook(str(sample)))
            ctx.period.year, ctx.period.month = 1405, 9
            win = MainWindow(ctx)
            win.show()
            for i in range(len(win.pages)):
                print('painting page', i, flush=True)
                win.goto(i)
                app.processEvents()
            win.set_theme("dark")
            app.processEvents()
            daily = win.pages[1]
            daily.model.setData(daily.model.index(2, 2), "۱۲۳,۴۵۶")
            self.assertEqual(daily.model.days[2].entries[daily.model.sellers[0][0]][0], 123456)
            daily.model.stack.undo()
            from app.ui import pdf_report
            pdf_report.export_month_pdf(ctx, str(Path(t) / "r.pdf"), 0, 1405, 9)
            self.assertTrue((Path(t) / "r.pdf").stat().st_size > 1000)
            win.close()
            db.close()


if __name__ == "__main__":
    unittest.main()
