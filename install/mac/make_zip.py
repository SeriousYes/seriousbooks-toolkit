"""Rebuild Install-SeriousBooks.zip (keeps the .command executable after a browser download + Finder unzip).

Run from the repo root:  python install/mac/make_zip.py
"""
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "Install-SeriousBooks.command"


def build(out: Path = HERE / "Install-SeriousBooks.zip") -> Path:
    zi = zipfile.ZipInfo(SRC.name, (2026, 1, 1, 0, 0, 0))
    zi.external_attr = (0o100755 << 16)  # regular file, rwxr-xr-x
    zi.create_system = 3                  # unix, so the mode is honoured
    zi.compress_type = zipfile.ZIP_DEFLATED
    with zipfile.ZipFile(out, "w") as z:
        z.writestr(zi, SRC.read_bytes())
    return out


if __name__ == "__main__":
    print(build())
