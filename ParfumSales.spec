# -*- mode: python ; coding: utf-8 -*-
# Build:  pyinstaller ParfumSales.spec            -> single-file  dist/ParfumSales-<ver>.exe
#         set ONEDIR=1 && pyinstaller ParfumSales.spec  -> folder dist/ParfumSales (used by the installer)
import os
import sys
from PyInstaller.utils.hooks import collect_all

sys.path.insert(0, os.path.abspath("."))
from app.version import APP_NAME, APP_VERSION  # single source of truth for the version

ONEDIR = os.environ.get("ONEDIR") == "1"
exe_name = APP_NAME if ONEDIR else f"{APP_NAME}-{APP_VERSION}"

datas, binaries, hiddenimports = [], [], []
for pkg in ("qtawesome", "jdatetime", "msoffcrypto", "openpyxl"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h
datas += [("app/assets", "app/assets")]            # fonts + icon
hiddenimports += ["PySide6.QtCharts", "PySide6.QtPdf"]

# modules we never use -> smaller exe
excludes = ["PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick", "PySide6.Qt3DCore",
            "PySide6.Qt3DRender", "PySide6.Qt3DInput", "PySide6.Qt3DLogic", "PySide6.Qt3DAnimation", "PySide6.Qt3DExtras",
            "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtQuick3D", "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets",
            "PySide6.QtBluetooth", "PySide6.QtNfc", "PySide6.QtSensors", "PySide6.QtSerialPort", "PySide6.QtLocation",
            "PySide6.QtPositioning", "PySide6.QtRemoteObjects", "PySide6.QtScxml", "PySide6.QtTest", "PySide6.QtSql",
            "PySide6.QtDesigner", "PySide6.QtHelp", "PySide6.QtDataVisualization", "PySide6.QtGraphs",
            "tkinter", "matplotlib", "numpy", "pandas", "scipy", "PIL"]

a = Analysis(["main.py"], pathex=["."], binaries=binaries, datas=datas, hiddenimports=hiddenimports,
             hookspath=[], runtime_hooks=[], excludes=excludes, noarchive=False)
pyz = PYZ(a.pure)

if ONEDIR:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=exe_name, console=False, icon="app/assets/icon.ico",
              version="version_info.txt", upx=False)
    coll = COLLECT(exe, a.binaries, a.datas, name=APP_NAME, upx=False)
else:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name=exe_name, console=False, icon="app/assets/icon.ico",
              version="version_info.txt", upx=False, runtime_tmpdir=None)
