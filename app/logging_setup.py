import logging
import sys
import traceback
from logging.handlers import RotatingFileHandler
from app.db.database import app_data_dir


def setup_logging():
    d = app_data_dir() / "logs"
    d.mkdir(parents=True, exist_ok=True)
    h = RotatingFileHandler(d / "app.log", maxBytes=1_000_000, backupCount=5, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(h)

    def hook(exc_type, exc, tb):
        logging.getLogger("uncaught").error("".join(traceback.format_exception(exc_type, exc, tb)))
        try:
            from PySide6.QtWidgets import QApplication, QMessageBox
            if QApplication.instance():
                QMessageBox.critical(None, "خطای برنامه",
                                     f"خطای غیرمنتظره رخ داد و در لاگ ثبت شد:\n{d / 'app.log'}\n\n{exc}")
        except Exception:
            pass
    sys.excepthook = hook
    return d
