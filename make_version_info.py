"""Generate version_info.txt (Windows file properties) from app/version.py."""
import re
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from app.version import APP_AUTHOR, APP_DISPLAY_NAME, APP_NAME, APP_VERSION  # noqa: E402

parts = [int(x) for x in re.findall(r"\d+", APP_VERSION)][:4]
parts += [0] * (4 - len(parts))
t = tuple(parts)
txt = f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={t}, prodvers={t}, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', '{APP_AUTHOR}'),
      StringStruct('FileDescription', '{APP_NAME} - Perfume shop sales tracker'),
      StringStruct('FileVersion', '{APP_VERSION}'),
      StringStruct('InternalName', '{APP_NAME}'),
      StringStruct('OriginalFilename', '{APP_NAME}-{APP_VERSION}.exe'),
      StringStruct('ProductName', '{APP_NAME}'),
      StringStruct('ProductVersion', '{APP_VERSION}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""
(root / "version_info.txt").write_text(txt, encoding="utf-8")
print("version_info.txt written for", APP_VERSION)
