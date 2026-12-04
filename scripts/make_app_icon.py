"""Genera assets/icon.ico (y assets/icon.png de 256) desde app_icon_pixmap, así el .exe y la ventana usan el mismo
dibujo. Cada tamaño se dibuja por separado (no se escala uno grande).

    python scripts/make_app_icon.py
"""
import os
import struct
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QBuffer, QIODevice          # noqa: E402
from PySide6.QtWidgets import QApplication              # noqa: E402

from vfxexplorer.widgets import app_icon_pixmap         # noqa: E402

SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def png_bytes(size):
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    app_icon_pixmap(size).toImage().save(buf, "PNG")
    return bytes(buf.data())


def main():
    app = QApplication.instance() or QApplication(sys.argv)  # noqa: F841
    images = [(s, png_bytes(s)) for s in SIZES]
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries, data = b"", b""
    for s, png in images:
        dim = 0 if s >= 256 else s
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(png), offset + len(data))
        data += png
    assets = os.path.join(ROOT, "assets")
    with open(os.path.join(assets, "icon.ico"), "wb") as f:
        f.write(header + entries + data)
    with open(os.path.join(assets, "icon.png"), "wb") as f:
        f.write(dict(images)[256])
    print("assets/icon.ico:", ", ".join(str(s) for s in SIZES))


if __name__ == "__main__":
    main()
