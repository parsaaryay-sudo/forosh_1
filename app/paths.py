import os
import sys
from pathlib import Path


def resource_path(*parts: str) -> str:
    base = getattr(sys, "_MEIPASS", None) or str(Path(__file__).resolve().parent.parent)
    return os.path.join(base, *parts)
